"""Read project source as UTF-8 text with normalized newlines."""

from __future__ import annotations

from pathlib import Path


def read_source(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if text and not text.endswith("\n"):
        text += "\n"
    return text


def excerpt(source: str, start: int, end: int) -> str:
    lines = source.splitlines()
    if not lines:
        return ""
    start_index = max(1, start)
    end_index = min(len(lines), max(start_index, end))
    return "\n".join(lines[start_index - 1 : end_index])
