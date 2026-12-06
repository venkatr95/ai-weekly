import httpx
import pytest

from web_change_agent.config import Settings
from web_change_agent.errors import RetrievalError, UrlGuardError
from web_change_agent.retrieval.http_client import Retriever
from web_change_agent.retrieval.robots import parse_robots


def _settings(**kwargs) -> Settings:
    base = dict(min_interval_seconds=0, retries=0, timeout_seconds=2, max_bytes=100_000, allow_private=False)
    base.update(kwargs)
    return Settings(**base)


def _resolver(host: str, port: int) -> list[str]:
    return ["93.184.216.34"]


def _client(handler, **kwargs) -> Retriever:
    return Retriever(_settings(**kwargs), transport=httpx.MockTransport(handler), resolver=_resolver, sleeper=lambda _seconds: None)


def test_redirect_to_loopback_is_not_requested() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "127.0.0.1":
            raise AssertionError("private host was requested")
        if request.url.path == "/robots.txt":
            return httpx.Response(404, text="missing")
        return httpx.Response(302, headers={"location": "http://127.0.0.1/secret"})

    with pytest.raises(UrlGuardError):
        _client(handler).fetch("https://example.com/pricing")


def test_robots_disallow_skips_the_page() -> None:
    requested: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requested.append(request.url.path)
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /pricing\n")
        return httpx.Response(200, text="<html><p>secret</p></html>")

    with pytest.raises(RetrievalError, match="robots.txt"):
        _client(handler).fetch("https://example.com/pricing")
    assert requested == ["/robots.txt"]


def test_specific_agent_rule_is_preferred() -> None:
    rules = parse_robots(
        "User-agent: web-change-intelligence-agent\nDisallow: /docs\n\nUser-agent: *\nDisallow: /\n",
        "web-change-intelligence-agent",
    )
    assert rules.blocks("/docs")
    assert not rules.blocks("/pricing")


def test_response_size_limit() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(404, text="no")
        return httpx.Response(200, text="x" * 80)

    with pytest.raises(RetrievalError, match="byte limit"):
        _client(handler, max_bytes=40).fetch("https://example.com/big")


def test_conditional_request_and_no_cookie_jar() -> None:
    seen: list[httpx.Headers] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(404, text="no")
        seen.append(request.headers)
        if request.headers.get("if-none-match") == '"abc"':
            return httpx.Response(304)
        return httpx.Response(200, text="<html><p>Hello</p></html>", headers={"etag": '"abc"', "set-cookie": "session=secret"})

    client = _client(handler)
    first = client.fetch("https://example.com/docs")
    second = client.fetch("https://example.com/docs", conditional=('"abc"', None))
    assert first.status == 200
    assert second.not_modified
    assert second.body == b""
    assert all(headers.get("cookie") is None for headers in seen)
    assert all(headers.get("authorization") is None for headers in seen)


def test_rebinding_on_a_later_resolve_is_rejected() -> None:
    calls = {"count": 0}

    def resolver(host: str, port: int) -> list[str]:
        calls["count"] += 1
        if calls["count"] >= 3:
            return ["10.0.0.4"]
        return ["93.184.216.34"]

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(404, text="no")
        return httpx.Response(302, headers={"location": "https://example.com/next"})

    client = Retriever(
        _settings(),
        transport=httpx.MockTransport(handler),
        resolver=resolver,
        sleeper=lambda _seconds: None,
    )
    with pytest.raises(UrlGuardError):
        client.fetch("https://example.com/start", check_robots=False)
