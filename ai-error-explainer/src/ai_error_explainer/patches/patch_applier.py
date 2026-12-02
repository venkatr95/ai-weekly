"""Apply a unified diff to one file of text."""

from __future__ import annotations

import re

from ai_error_explainer.errors import PatchError

_HUNK = re.compile(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def apply_unified_diff(original: str, diff: str) -> str:
    """Apply hunks from a unified diff. The original text is not modified."""

    orig = _normalize(original).splitlines()
    lines = diff.splitlines()
    index = 0
    while index < len(lines) and not lines[index].startswith("@@"):
        index += 1
    if index >= len(lines):
        raise PatchError("The diff does not contain any hunks.")
    result: list[str] = []
    cursor = 0
    while index < len(lines):
        header = _HUNK.match(lines[index])
        if not header:
            raise PatchError("The diff contains a malformed hunk header.")
        start = int(header.group(1)) - 1
        if start < cursor:
            raise PatchError("The diff hunks overlap.")
        result.extend(orig[cursor:start])
        cursor = start
        index += 1
        while index < len(lines) and not lines[index].startswith("@@"):
            hunk_line = lines[index]
            if hunk_line.startswith("\\"):
                index += 1
                continue
            if hunk_line.startswith("+"):
                result.append(hunk_line[1:])
            elif hunk_line.startswith("-"):
                _require_match(orig, cursor, hunk_line[1:])
                cursor += 1
            elif hunk_line.startswith(" "):
                _require_match(orig, cursor, hunk_line[1:])
                result.append(orig[cursor])
                cursor += 1
            elif hunk_line == "":
                raise PatchError("The diff contains an empty hunk line.")
            else:
                raise PatchError("The diff contains an unexpected hunk line.")
            index += 1
    result.extend(orig[cursor:])
    text = "\n".join(result)
    if text and not text.endswith("\n"):
        text += "\n"
    return text


def _require_match(orig: list[str], cursor: int, expected: str) -> None:
    if cursor >= len(orig) or orig[cursor] != expected:
        found = orig[cursor] if cursor < len(orig) else "<end of file>"
        raise PatchError(f"The diff does not match the file near line {cursor + 1}: expected {expected!r}, found {found!r}.")


def _normalize(text: str) -> str:
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    if normalized and not normalized.endswith("\n"):
        normalized += "\n"
    return normalized
