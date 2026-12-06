"""Optional browser rendering. The default path never imports Playwright."""

from __future__ import annotations

from collections.abc import Callable

from web_change_agent.errors import AgentError
from web_change_agent.security.url_guard import validate_url

Guard = Callable[[str], None]

MISSING = (
    "JavaScript rendering needs the optional Playwright package. "
    "Install it in this environment and install a browser, then retry with --render-js. "
    "The static extractor was not replaced with an empty page."
)


def render_html(
    url: str,
    *,
    wait_selector: str | None = None,
    timeout_ms: int = 15000,
    allow_private: bool = False,
    guard: Guard | None = None,
) -> str:
    """Render a public page in a browser. Host scripts are not run in this process."""

    if guard is not None:
        guard(url)
    else:
        validate_url(url, allow_private=allow_private)
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise AgentError(MISSING) from exc
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            try:
                page = browser.new_page()
                page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
                if wait_selector:
                    page.wait_for_selector(wait_selector, timeout=timeout_ms)
                return page.content()
            finally:
                browser.close()
    except AgentError:
        raise
    except Exception as exc:
        raise AgentError(f"Browser rendering failed ({exc.__class__.__name__}).") from exc
