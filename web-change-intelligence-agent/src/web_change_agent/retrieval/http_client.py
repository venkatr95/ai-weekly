"""Retrieve a public page and re-check the destination after every redirect."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from urllib.parse import urljoin, urlsplit, urlunsplit

import httpx

from web_change_agent.config import Settings
from web_change_agent.errors import RetrievalError, UrlGuardError
from web_change_agent.retrieval.robots import RobotsRules, parse_robots
from web_change_agent.security.url_guard import validate_url

REDIRECTS = {301, 302, 303, 307, 308}
KEPT_HEADERS = ("etag", "last-modified", "content-type", "cache-control", "date")
Resolver = Callable[[str, int], list[str]]
Sleeper = Callable[[float], None]


@dataclass
class Retrieval:
    requested_url: str
    final_url: str
    status: int | None
    headers: dict[str, str]
    body: bytes
    duration_seconds: float
    not_modified: bool = False
    warnings: list[str] = field(default_factory=list)
    content_type: str | None = None
    etag: str | None = None
    last_modified: str | None = None


class Retriever:
    def __init__(
        self,
        settings: Settings,
        *,
        transport: httpx.BaseTransport | None = None,
        resolver: Resolver | None = None,
        sleeper: Sleeper = time.sleep,
    ) -> None:
        self.settings = settings
        self.transport = transport
        self.resolver = resolver
        self.sleeper = sleeper
        self._last_request: dict[str, float] = {}
        self._robots: dict[str, RobotsRules] = {}
        self._delays: dict[str, float] = {}

    def ensure_allowed(self, url: str) -> list[str]:
        """Validate the destination and robots.txt without downloading the page body."""

        checked = validate_url(url, resolver=self.resolver, allow_private=self.settings.allow_private)
        rules, warnings = self._rules(checked)
        path = urlsplit(url).path or "/"
        if rules.blocks(path):
            raise RetrievalError(f"robots.txt disallows {path}. The page was not retrieved.")
        return warnings

    def fetch(
        self,
        url: str,
        *,
        conditional: tuple[str | None, str | None] | None = None,
        check_robots: bool = True,
    ) -> Retrieval:
        started = time.perf_counter()
        checked = validate_url(url, resolver=self.resolver, allow_private=self.settings.allow_private)
        warnings: list[str] = []
        if check_robots:
            rules, robot_warnings = self._rules(checked)
            warnings.extend(robot_warnings)
            path = urlsplit(url).path or "/"
            if rules.blocks(path):
                raise RetrievalError(f"robots.txt disallows {path}. The page was not retrieved.")
            if rules.crawl_delay:
                self._delays[checked.host] = max(self._delays.get(checked.host, 0.0), rules.crawl_delay)
        current = url
        chain: list[str] = []
        for hop in range(self.settings.max_redirects + 1):
            checked = validate_url(current, resolver=self.resolver, allow_private=self.settings.allow_private)
            self._pace(checked.host)
            status, headers, body = self._send(
                current,
                conditional if hop == 0 else None,
            )
            if status not in REDIRECTS:
                kept = _kept(headers)
                if chain:
                    warnings.append(f"Redirected across {len(chain)} hop(s).")
                return Retrieval(
                    requested_url=url,
                    final_url=str(current),
                    status=status,
                    headers=kept,
                    body=b"" if status == 304 else body,
                    duration_seconds=time.perf_counter() - started,
                    not_modified=status == 304,
                    warnings=warnings,
                    content_type=kept.get("content-type"),
                    etag=kept.get("etag"),
                    last_modified=kept.get("last-modified"),
                )
            location = _header(headers, "location")
            if not location:
                raise RetrievalError("The server returned a redirect without a location.")
            if hop == self.settings.max_redirects:
                raise RetrievalError(f"The redirect chain exceeded {self.settings.max_redirects} hops.")
            current = urljoin(current, location)
            chain.append(current)
        raise RetrievalError(f"The redirect chain exceeded {self.settings.max_redirects} hops.")

    def _rules(self, checked) -> tuple[RobotsRules, list[str]]:
        origin = urlunsplit((checked.scheme, _netloc(checked.host, checked.port, checked.scheme), "", "", ""))
        if origin in self._robots:
            return self._robots[origin], []
        robots_url = origin + "/robots.txt"
        try:
            status, _headers, body = self._send_checked(robots_url)
        except (RetrievalError, UrlGuardError) as exc:
            self._robots[origin] = RobotsRules(())
            return self._robots[origin], [f"robots.txt could not be read ({exc}). The page request continued."]
        if status != 200:
            self._robots[origin] = RobotsRules(())
            return self._robots[origin], [f"robots.txt returned HTTP {status}. No disallow rules were applied."]
        rules = parse_robots(body.decode("utf-8", errors="replace"), "web-change-intelligence-agent")
        self._robots[origin] = rules
        return rules, []

    def _send_checked(self, url: str) -> tuple[int, dict[str, str], bytes]:
        checked = validate_url(url, resolver=self.resolver, allow_private=self.settings.allow_private)
        self._pace(checked.host)
        return self._send(url, None)

    def _send(
        self,
        url: str,
        conditional: tuple[str | None, str | None] | None,
    ) -> tuple[int, dict[str, str], bytes]:
        headers = {
            "user-agent": self.settings.user_agent,
            "accept": "text/html,application/xhtml+xml,text/plain;q=0.9,*/*;q=0.1",
        }
        if conditional:
            etag, modified = conditional
            if etag:
                headers["if-none-match"] = etag
            if modified:
                headers["if-modified-since"] = modified
        attempts = self.settings.retries + 1
        for attempt in range(attempts):
            try:
                status, response_headers, body = self._read(url, headers)
            except RetrievalError:
                raise
            except httpx.TimeoutException as exc:
                if attempt + 1 >= attempts:
                    raise RetrievalError("The request timed out.") from exc
                self.sleeper(0.2)
                continue
            except httpx.HTTPError as exc:
                raise RetrievalError(f"The request failed ({exc.__class__.__name__}).") from exc
            if status in {502, 503, 504} and attempt + 1 < attempts:
                self.sleeper(0.2)
                continue
            return status, response_headers, body
        raise RetrievalError("The request failed.")

    def _read(self, url: str, headers: dict[str, str]) -> tuple[int, dict[str, str], bytes]:
        with httpx.Client(
            transport=self.transport,
            follow_redirects=False,
            timeout=self.settings.timeout_seconds,
        ) as client:
            with client.stream("GET", url, headers=headers) as response:
                chunks: list[bytes] = []
                total = 0
                for chunk in response.iter_bytes():
                    total += len(chunk)
                    if total > self.settings.max_bytes:
                        raise RetrievalError(
                            f"The response exceeds the {self.settings.max_bytes} byte limit and was discarded."
                        )
                    chunks.append(chunk)
                return response.status_code, dict(response.headers), b"".join(chunks)

    def _pace(self, host: str) -> None:
        interval = max(self.settings.min_interval_seconds, self._delays.get(host, 0.0))
        if interval <= 0:
            self._last_request[host] = time.monotonic()
            return
        previous = self._last_request.get(host)
        now = time.monotonic()
        if previous is not None:
            remaining = interval - (now - previous)
            if remaining > 0:
                self.sleeper(remaining)
        self._last_request[host] = time.monotonic()


def _netloc(host: str, port: int, scheme: str) -> str:
    if (scheme == "https" and port == 443) or (scheme == "http" and port == 80):
        return host
    return f"{host}:{port}"


def _header(headers: dict[str, str], name: str) -> str | None:
    for key, value in headers.items():
        if key.lower() == name:
            return value
    return None


def _kept(headers: dict[str, str]) -> dict[str, str]:
    found: dict[str, str] = {}
    for key, value in headers.items():
        lowered = key.lower()
        if lowered in KEPT_HEADERS:
            found[lowered] = value
    return found
