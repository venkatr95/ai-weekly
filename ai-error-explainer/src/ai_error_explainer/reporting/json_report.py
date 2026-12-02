"""JSON report generated from the same model as the Markdown report."""

from __future__ import annotations

from ai_error_explainer.schemas.report import DiagnosisReport


def render_json(report: DiagnosisReport) -> str:
    return report.model_dump_json(indent=2)
