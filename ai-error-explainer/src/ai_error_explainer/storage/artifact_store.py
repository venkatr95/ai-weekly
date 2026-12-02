"""Write the files a developer can re-open without the database."""

from __future__ import annotations

from pathlib import Path

from ai_error_explainer.reporting.report_generator import render_report
from ai_error_explainer.schemas.report import DiagnosisReport


def write_artifacts(directory: Path, report: DiagnosisReport, failure_text: str) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "report.md").write_text(render_report(report, "markdown"), encoding="utf-8")
    (directory / "report.json").write_text(render_report(report, "json"), encoding="utf-8")
    diff = report.proposed_patch.unified_diff if report.proposed_patch else ""
    (directory / "patch.diff").write_text(diff, encoding="utf-8")
    (directory / "failure.txt").write_text(failure_text, encoding="utf-8")
