"""Detect a delimiter from the header area. An explicit delimiter always wins."""

from __future__ import annotations

import csv
from collections import Counter

_CANDIDATES = (",", ";", "\t", "|")


def detect_delimiter(text: str, explicit: str | None) -> tuple[str, list[str]]:
    if explicit:
        if explicit == r"\t":
            return "\t", []
        return explicit, []
    sample = text[:8192]
    if not sample.strip():
        return ",", ["The file is empty. Comma was assumed as the delimiter."]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
        if dialect.delimiter in _CANDIDATES:
            return dialect.delimiter, []
    except csv.Error:
        pass
    first = sample.splitlines()[0] if sample.splitlines() else ""
    counts = Counter({item: first.count(item) for item in _CANDIDATES})
    delimiter, count = counts.most_common(1)[0]
    if count == 0:
        return ",", ["No delimiter was detected. Comma was assumed."]
    return delimiter, []
