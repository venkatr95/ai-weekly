"""Summarize a diff for the report without applying it."""

from __future__ import annotations


def review_notes(diff: str) -> list[str]:
    added = 0
    removed = 0
    for line in diff.splitlines():
        if line.startswith("+++") or line.startswith("---"):
            continue
        if line.startswith("+"):
            added += 1
        elif line.startswith("-"):
            removed += 1
    notes = [f"The diff adds {added} line(s) and removes {removed} line(s)."]
    if added + removed > 40:
        notes.append("The diff is larger than a few lines. Review it before applying.")
    return notes
