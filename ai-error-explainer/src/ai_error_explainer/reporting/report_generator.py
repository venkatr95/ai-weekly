"""Render a diagnosis report."""

from __future__ import annotations

from ai_error_explainer.reporting.json_report import render_json
from ai_error_explainer.reporting.markdown_report import render_markdown
from ai_error_explainer.schemas.report import DiagnosisReport


def render_report(report: DiagnosisReport, report_format: str) -> str:
    if report_format == "json":
        return render_json(report)
    if report_format == "markdown":
        return render_markdown(report)
    raise ValueError(f"Unknown format {report_format!r}.")
