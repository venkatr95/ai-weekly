"""Export flagged rows and quality issues. The source file is not modified."""

from __future__ import annotations

import csv
from pathlib import Path

from csv_detective.schemas.finding import FindingCategory
from csv_detective.schemas.report import AnalysisReport


def export_outliers(report: AnalysisReport, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=["finding_id", "column", "row", "method", "severity", "value"],
        )
        writer.writeheader()
        for finding in report.findings:
            if finding.category != FindingCategory.outlier or finding.method == "method_disagreement":
                continue
            values = finding.calculated_values.get("flagged_values") or []
            rows = finding.affected_rows
            for index, row in enumerate(rows):
                writer.writerow(
                    {
                        "finding_id": finding.finding_id,
                        "column": finding.affected_columns[0] if finding.affected_columns else "",
                        "row": row,
                        "method": finding.method,
                        "severity": finding.severity.value,
                        "value": values[index] if index < len(values) else "",
                    }
                )


def export_issues(report: AnalysisReport, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=["finding_id", "category", "severity", "method", "columns", "row_count", "title"],
        )
        writer.writeheader()
        for finding in report.findings:
            if finding.category not in {FindingCategory.quality, FindingCategory.categorical}:
                continue
            writer.writerow(
                {
                    "finding_id": finding.finding_id,
                    "category": finding.category.value,
                    "severity": finding.severity.value,
                    "method": finding.method,
                    "columns": "|".join(finding.affected_columns),
                    "row_count": len(finding.affected_rows),
                    "title": finding.title,
                }
            )
