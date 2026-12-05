"""One place that fills the fields every finding must carry."""

from __future__ import annotations

from typing import Any

from csv_detective.numbers import plain
from csv_detective.schemas.finding import Finding, FindingCategory, Severity


def build_finding(
    *,
    finding_id: str,
    category: FindingCategory,
    severity: Severity,
    title: str,
    description: str,
    method: str,
    columns: list[str],
    rows: list[int],
    parameters: dict[str, Any],
    calculated_values: dict[str, Any],
    limitations: list[str],
    sample_size: int,
    fingerprint: str,
    missing_treatment: str = "Rows with a missing value in a required column were left out of that calculation.",
    explanation: str | None = None,
) -> Finding:
    unique_rows = sorted(set(int(row) for row in rows))
    return Finding(
        finding_id=finding_id,
        category=category,
        severity=severity,
        title=title,
        description=description,
        affected_columns=columns,
        affected_rows=unique_rows,
        method=method,
        parameters=plain(parameters),
        calculated_values=plain(calculated_values),
        explanation=explanation,
        limitations=limitations,
        sample_size=sample_size,
        missing_treatment=missing_treatment,
        dataset_fingerprint=fingerprint,
    )
