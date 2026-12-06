"""Allow only public HTTP and HTTPS destinations.

Every request and every redirect is checked again. A hostname that resolves to
any private, loopback, link-local, or reserved address is rejected.
"""

from __future__ import annotations

import ipaddress
import re
import socket
from dataclasses import dataclass
from urllib.parse import urlsplit

from web_change_agent.errors import UrlGuardError

_BLOCKED_NETWORKS = tuple(
    ipaddress.ip_network(item)
    for item in (
        "0.0.0.0/8",
        "10.0.0.0/8",
        "100.64.0.0/10",
        "127.0.0.0/8",
        "169.254.0.0/16",
        "172.16.0.0/12",
        "192.0.0.0/24",
        "192.0.2.0/24",
        "192.168.0.0/16",
        "198.18.0.0/15",
        "198.51.100.0/24",
        "203.0.113.0/24",
        "224.0.0.0/4",
        "240.0.0.0/4",
        "255.255.255.255/32",
        "::/128",
        "::1/128",
        "fc00::/7",
        "fe80::/10",
        "ff00::/8",
        "2001:db8::/32",
    )
)

_BLOCKED_HOSTS = {
    "localhost",
    "localhost.localdomain",
    "metadata.google.internal",
    "metadata.google.com",
}

_BLOCKED_SUFFIXES = (
    ".localhost",
    ".local",
    ".internal",
    ".intranet",
    ".lan",
    ".home.arpa",
)


@dataclass(frozen=True)
class CheckedURL:
    url: str
    scheme: str
    host: str
    port: int
    addresses: tuple[str, ...]


def default_resolver(host: str, port: int) -> list[str]:
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise UrlGuardError(f"The host {host} did not resolve.") from exc
    addresses = []
    for info in infos:
        address = info[4][0]
        if address not in addresses:
            addresses.append(address)
    return addresses


def is_public_ip(value: str) -> bool:
    try:
        address = ipaddress.ip_address(value.split("%", 1)[0])
    except ValueError:
        return False
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped is not None:
        address = address.ipv4_mapped
    if (
        address.is_private
        or address.is_loopback
        or address.is_link_local
        or address.is_multicast
        or address.is_reserved
        or address.is_unspecified
    ):
        return False
    return not any(address in network for network in _BLOCKED_NETWORKS)


def _literal_addresses(host: str) -> list[str] | None:
    """Return one address when the host is an IP literal. Names return None."""

    if re.fullmatch(r"\d+", host):
        number = int(host)
        if number < 0 or number > 0xFFFFFFFF:
            raise UrlGuardError("The numeric host is not an IPv4 address.")
        return [str(ipaddress.IPv4Address(number))]
    if re.fullmatch(r"\d+(\.\d+){0,3}", host):
        parts = host.split(".")
        if len(parts) != 4 or any(len(part) > 1 and part.startswith("0") for part in parts):
            raise UrlGuardError(f"The host {host} is not a public IPv4 address.")
        try:
            address = ipaddress.IPv4Address(host)
        except ipaddress.AddressValueError as exc:
            raise UrlGuardError(f"The host {host} is not a public IPv4 address.") from exc
        return [str(address)]
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return None
    return [str(address)]


def validate_url(
    url: str,
    *,
    resolver=None,
    allow_private: bool = False,
) -> CheckedURL:
    """Reject non-HTTP schemes, credentials, and non-public addresses."""

    parsed = urlsplit(url.strip())
    if parsed.scheme not in {"http", "https"}:
        raise UrlGuardError("Only http and https URLs can be monitored.")
    if parsed.username or parsed.password:
        raise UrlGuardError("URLs that contain a username or password are not allowed.")
    host = parsed.hostname
    if not host:
        raise UrlGuardError("The URL does not contain a host.")
    host = host.rstrip(".").lower()
    if "%" in host:
        raise UrlGuardError("The URL host contains a zone identifier.")
    try:
        host.encode("idna")
    except UnicodeError as exc:
        raise UrlGuardError("The URL host is not valid internationalized text.") from exc
    if host in _BLOCKED_HOSTS or host.endswith(_BLOCKED_SUFFIXES):
        raise UrlGuardError(f"The host {host} is not a public destination.")
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    literals = _literal_addresses(host)
    if literals is not None:
        addresses = literals
    else:
        resolve = resolver or default_resolver
        try:
            addresses = list(resolve(host, port))
        except UrlGuardError:
            raise
        except Exception as exc:
            raise UrlGuardError(f"The host {host} did not resolve.") from exc
        if not addresses:
            raise UrlGuardError(f"The host {host} did not resolve.")
        if not allow_private:
            for address in addresses:
                if not is_public_ip(address):
                    raise UrlGuardError(
                        f"The host {host} resolves to {address}, which is not a public destination."
                    )
    if not allow_private:
        for address in addresses:
            if not is_public_ip(address):
                raise UrlGuardError(f"The address {address} is not a public destination.")
    return CheckedURL(url=url.strip(), scheme=parsed.scheme, host=host, port=port, addresses=tuple(addresses))
