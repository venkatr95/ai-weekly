"""Whitespace, link, and timestamp normalization used before comparison."""

from __future__ import annotations

import hashlib
import re
from urllib.parse import parse_qsl, urlsplit, urlunsplit

TRACKING_PARAMETERS = frozenset(
    {
        "utm_source",
        "utm_medium",
        "utm_campaign",
        "utm_term",
        "utm_content",
        "utm_id",
        "fbclid",
        "gclid",
        "gclsrc",
        "dclid",
        "msclkid",
        "mc_cid",
        "mc_eid",
        "igshid",
        "_ga",
        "yclid",
        "twclid",
        "ref_src",
    }
)

_TIMESTAMP_LINE = re.compile(
    r"(?i)^(last updated|last modified|generated at|page generated|retrieved at)\b"
)
_TIMESTAMP_ONLY = re.compile(
    r"\d{4}-\d{2}-\d{2}(?:[ tT]\d{2}:\d{2}(?::\d{2})?(?:Z|[+-]\d{2}:\d{2})?)?$"
)


def collapse_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace("\xa0", " ")).strip()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def is_dynamic_timestamp(text: str) -> bool:
    cleaned = collapse_whitespace(text)
    if not cleaned:
        return False
    if _TIMESTAMP_LINE.match(cleaned):
        return True
    return _TIMESTAMP_ONLY.fullmatch(cleaned) is not None


def normalize_href(href: str) -> str:
    raw = href.strip()
    if not raw or raw.startswith(("#", "mailto:", "javascript:", "data:")):
        if raw.lower().startswith("javascript:") or raw.lower().startswith("data:"):
            return ""
        return raw
    parsed = urlsplit(raw)
    kept = [
        (key, value)
        for key, value in parse_qsl(parsed.query, keep_blank_values=True)
        if key.lower() not in TRACKING_PARAMETERS
    ]
    query = "&".join(f"{key}={value}" if value else key for key, value in kept)
    return urlunsplit((parsed.scheme, parsed.netloc, parsed.path, query, parsed.fragment))


def tracking_only_difference(previous: list[str], current: list[str]) -> bool:
    if len(previous) != len(current) or not previous:
        return False
    raw_differs = False
    for old, new in zip(previous, current):
        if old == new:
            continue
        raw_differs = True
        if normalize_href(old) != normalize_href(new):
            return False
    return raw_differs
