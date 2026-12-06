from web_change_agent.errors import UrlGuardError
from web_change_agent.security.url_guard import is_public_ip, validate_url

import pytest


def _public(host: str, port: int) -> list[str]:
    return ["93.184.216.34"]


def test_public_address_is_allowed() -> None:
    checked = validate_url("https://example.com/pricing", resolver=_public)
    assert checked.host == "example.com"
    assert checked.addresses == ("93.184.216.34",)


@pytest.mark.parametrize(
    "url",
    [
        "file:///C:/windows/win.ini",
        "javascript:alert(1)",
        "ftp://example.com/file",
        "https://user:secret@example.com/",
        "http://127.0.0.1/admin",
        "http://2130706433/",
        "http://10.1.2.3/",
        "http://192.168.1.20/pricing",
        "http://169.254.169.254/latest/meta-data",
        "http://[::1]/",
        "http://localhost/pricing",
        "http://metadata.google.internal/",
        "http://app.internal/status",
        "http://127.1/",
    ],
)
def test_blocked_destinations(url: str) -> None:
    with pytest.raises(UrlGuardError):
        validate_url(url, resolver=lambda host, port: ["127.0.0.1"])


def test_hostname_that_resolves_to_a_private_address_is_blocked() -> None:
    with pytest.raises(UrlGuardError):
        validate_url("https://example.com/pricing", resolver=lambda host, port: ["93.184.216.34", "10.0.0.8"])


def test_decimal_and_mapped_addresses() -> None:
    assert is_public_ip("93.184.216.34")
    assert not is_public_ip("127.0.0.1")
    assert not is_public_ip("::ffff:127.0.0.1")
    assert not is_public_ip("100.64.1.1")


def test_allow_private_is_explicit() -> None:
    checked = validate_url("http://127.0.0.1:8765/pricing", allow_private=True)
    assert checked.host == "127.0.0.1"
