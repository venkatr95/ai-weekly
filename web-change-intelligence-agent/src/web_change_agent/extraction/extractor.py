"""Extract headings, paragraphs, lists, and tables. Drop known page chrome."""

from __future__ import annotations

import re

from bs4 import BeautifulSoup, Tag

from web_change_agent.normalization.text import (
    TRACKING_PARAMETERS,
    collapse_whitespace,
    is_dynamic_timestamp,
    normalize_href,
    sha256_text,
)
from web_change_agent.schemas.snapshot import ContentBlock, LinkRef, NoiseRegion, SnapshotBody

_NOISE_ATTR = re.compile(
    r"(cookie|consent|gdpr|advert|adsby|sponsor|newsletter|popup|modal|social-share|share-buttons)",
    re.IGNORECASE,
)
_CONTENT_TAGS = ("h1", "h2", "h3", "h4", "h5", "h6", "p", "li", "tr")
_HEADINGS = {"h1", "h2", "h3", "h4", "h5", "h6"}


def extract_html(
    html: str,
    *,
    include_selectors: list[str] | None = None,
    exclude_selectors: list[str] | None = None,
    mode: str = "static",
) -> SnapshotBody:
    include_selectors = list(include_selectors or [])
    exclude_selectors = list(exclude_selectors or [])
    warnings: list[str] = []
    soup = BeautifulSoup(html or "", "html.parser")
    title = collapse_whitespace(soup.title.get_text(" ", strip=True)) if soup.title else None
    if not title:
        title = None

    for tag in soup.find_all(["script", "style", "noscript", "svg", "iframe", "template"]):
        tag.decompose()

    if include_selectors:
        selected: list[Tag] = []
        for selector in include_selectors:
            try:
                selected.extend(tag for tag in soup.select(selector) if isinstance(tag, Tag))
            except Exception:
                warnings.append(f"The include selector {selector!r} is not valid and was ignored.")
        if not selected:
            warnings.append("An include selector matched no elements.")
            return _empty(title, warnings, include_selectors, exclude_selectors, mode, unreliable=True)
        fragment = BeautifulSoup("<div></div>", "html.parser")
        root = fragment.div
        assert root is not None
        for element in selected:
            root.append(element.extract())
        soup = fragment
        noise: list[NoiseRegion] = []
    else:
        noise = _noise_regions(soup)
        _drop_chrome(soup)

    for selector in exclude_selectors:
        try:
            matches = [tag for tag in soup.select(selector) if isinstance(tag, Tag)]
        except Exception:
            warnings.append(f"The exclude selector {selector!r} is not valid and was ignored.")
            continue
        if not matches:
            warnings.append(f"The exclude selector {selector!r} matched no elements.")
        for element in matches:
            element.decompose()

    blocks, headings, timestamp_noise = _blocks(soup)
    noise.extend(timestamp_noise)
    normalized = "\n".join(block.text for block in blocks)
    unreliable = not normalized.strip()
    if unreliable:
        warnings.append("Extracted content is empty.")
        if re.search(r"<script\b", html or "", re.IGNORECASE):
            warnings.append(
                "The page includes scripts and the extracted text is empty. "
                "Static extraction may have missed rendered content."
            )
    return SnapshotBody(
        raw_html=html or "",
        title=title,
        headings=headings,
        blocks=blocks,
        noise=noise,
        normalized_text=normalized,
        warnings=warnings,
        unreliable=unreliable,
        normalization={
            "tracking_parameters": sorted(TRACKING_PARAMETERS),
            "dropped_regions": ["nav", "footer", "aside", "cookie", "advertisement"],
            "include_selectors": include_selectors,
            "exclude_selectors": exclude_selectors,
            "whitespace": "collapsed",
        },
        extraction_mode=mode,
    )


def _empty(
    title: str | None,
    warnings: list[str],
    include_selectors: list[str],
    exclude_selectors: list[str],
    mode: str,
    *,
    unreliable: bool,
) -> SnapshotBody:
    warnings.append("Extracted content is empty.")
    return SnapshotBody(
        raw_html="",
        title=title,
        warnings=warnings,
        unreliable=unreliable,
        normalization={
            "tracking_parameters": sorted(TRACKING_PARAMETERS),
            "include_selectors": include_selectors,
            "exclude_selectors": exclude_selectors,
            "whitespace": "collapsed",
        },
        extraction_mode=mode,
    )


def _matches_noise(element: Tag) -> bool:
    classes = " ".join(element.get("class") or [])
    identity = f"{element.get('id') or ''} {classes}"
    role = (element.get("role") or "").lower()
    if role in {"navigation", "contentinfo"}:
        return True
    return _NOISE_ATTR.search(identity) is not None


def _outermost(elements: list[Tag]) -> list[Tag]:
    chosen: list[Tag] = []
    identity = set(elements)
    for element in elements:
        if any(isinstance(parent, Tag) and parent in identity for parent in element.parents):
            continue
        chosen.append(element)
    return chosen


def _noise_regions(soup: BeautifulSoup) -> list[NoiseRegion]:
    regions: list[NoiseRegion] = []
    groups: dict[str, list[Tag]] = {
        "navigation": [tag for tag in soup.find_all("nav") if isinstance(tag, Tag)],
        "footer": [tag for tag in soup.find_all("footer") if isinstance(tag, Tag)],
        "cookie_banner": [],
        "advertisement": [],
    }
    for element in soup.find_all(True):
        if not isinstance(element, Tag) or not _matches_noise(element):
            continue
        if element.name in {"nav", "footer", "aside"}:
            continue
        identity = f"{element.get('id') or ''} {' '.join(element.get('class') or [])}".lower()
        if "advert" in identity or "adsby" in identity or "sponsor" in identity:
            groups["advertisement"].append(element)
        else:
            groups["cookie_banner"].append(element)
    for kind, elements in groups.items():
        elements = _outermost(elements)
        if not elements:
            continue
        text = collapse_whitespace(" ".join(element.get_text(" ", strip=True) for element in elements))
        raw = "".join(str(element) for element in elements)
        regions.append(NoiseRegion(kind=kind, text=text, raw_html_hash=sha256_text(raw)))
    return regions


def _drop_chrome(soup: BeautifulSoup) -> None:
    for element in list(soup.find_all(["nav", "footer", "aside"])):
        element.decompose()
    for element in list(soup.find_all(True)):
        if isinstance(element, Tag) and _matches_noise(element):
            element.decompose()


def _blocks(soup: BeautifulSoup) -> tuple[list[ContentBlock], list[str], list[NoiseRegion]]:
    blocks: list[ContentBlock] = []
    headings: list[str] = []
    timestamps: list[str] = []
    section = "Page"
    counts: dict[str, int] = {}
    for element in soup.find_all(_CONTENT_TAGS):
        if not isinstance(element, Tag):
            continue
        if element.name != "tr" and element.find_parent("tr") is not None:
            continue
        if element.name != "li" and element.find_parent("li") is not None:
            continue
        if element.find_parent("p") is not None:
            continue
        raw = element.get_text(" ", strip=False)
        text = collapse_whitespace(raw)
        if not text:
            continue
        if is_dynamic_timestamp(text):
            timestamps.append(text)
            continue
        if element.name in _HEADINGS:
            section = text
            headings.append(text)
            kind = "heading"
        elif element.name == "li":
            kind = "list_item"
        elif element.name == "tr":
            cells = [
                collapse_whitespace(cell.get_text(" ", strip=True))
                for cell in element.find_all(["th", "td"])
            ]
            text = " | ".join(cell for cell in cells if cell)
            raw = text
            kind = "table_row"
            if not text:
                continue
        else:
            kind = "paragraph"
        key = f"{section}:{kind}"
        index = counts.get(key, 0)
        counts[key] = index + 1
        blocks.append(
            ContentBlock(
                kind=kind,
                section=section,
                text=text,
                raw_text=collapse_whitespace(raw) if raw == text else raw.strip(),
                location=f"{section} / {kind} {index}",
                links=_links(element),
            )
        )
    extra: list[NoiseRegion] = []
    if timestamps:
        joined = "\n".join(timestamps)
        extra.append(NoiseRegion(kind="dynamic_timestamp", text=joined, raw_html_hash=sha256_text(joined)))
    return blocks, headings, extra


def _links(element: Tag) -> list[LinkRef]:
    refs: list[LinkRef] = []
    for anchor in element.find_all("a"):
        if not isinstance(anchor, Tag):
            continue
        href = (anchor.get("href") or "").strip()
        refs.append(
            LinkRef(
                text=collapse_whitespace(anchor.get_text(" ", strip=True)),
                href=href,
                normalized_href=normalize_href(href),
            )
        )
    return refs
