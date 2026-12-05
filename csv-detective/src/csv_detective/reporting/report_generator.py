"""Choose a renderer."""

from __future__ import annotations

from csv_detective.reporting.json_report import render_json
from csv_detective.reporting.markdown_report import render_markdown
from csv_detective.schemas.report import AnalysisReport


def render(report: AnalysisReport, report_format: str) -> str:
    if report_format == "json":
        return render_json(report)
    if report_format == "markdown":
        return render_markdown(report)
    raise ValueError("format must be markdown or json.")
