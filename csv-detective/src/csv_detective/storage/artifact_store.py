"""Write a report next to the session index."""

from __future__ import annotations

from pathlib import Path

from csv_detective.schemas.report import AnalysisReport


def write_artifact(directory: Path, report: AnalysisReport) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{report.session_id}.json"
    path.write_text(report.model_dump_json(indent=2), encoding="utf-8")
    return path
