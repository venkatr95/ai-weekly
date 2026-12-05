"""JSON uses the same Pydantic report as the Markdown renderer."""

from __future__ import annotations

from csv_detective.schemas.report import AnalysisReport


def render_json(report: AnalysisReport) -> str:
    return report.model_dump_json(indent=2)
