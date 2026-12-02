"""Ground evidence excerpts in the files they cite."""

from __future__ import annotations

from pathlib import Path

from ai_error_explainer.analysis.source_loader import excerpt, read_source
from ai_error_explainer.schemas.diagnosis import CodeEvidence


def validate_evidence(items: list[CodeEvidence], root: Path) -> list[str]:
    problems: list[str] = []
    seen: set[str] = set()
    for item in items:
        if item.evidence_id in seen:
            problems.append(f"{item.evidence_id} is duplicated.")
        seen.add(item.evidence_id)
        path = root / item.file_path
        if not path.is_file():
            problems.append(f"{item.evidence_id} cites a missing file.")
            continue
        try:
            text = read_source(path)
        except OSError:
            problems.append(f"{item.evidence_id} could not be read.")
            continue
        snippet = excerpt(text, item.start_line, item.end_line)
        if snippet.strip() != item.excerpt.strip():
            problems.append(f"{item.evidence_id} does not match {item.file_path}.")
    return problems
