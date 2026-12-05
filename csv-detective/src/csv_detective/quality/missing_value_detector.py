"""Missing cells, empty rows, and columns that are missing together."""

from __future__ import annotations

import pandas as pd

from csv_detective.config import AnalysisSettings
from csv_detective.findings.evidence_collector import rows_where, slug
from csv_detective.findings.finding_builder import build_finding
from csv_detective.ingestion.csv_loader import LoadedTable, user_columns
from csv_detective.schemas.dataset import DatasetProfile
from csv_detective.schemas.finding import Finding, FindingCategory, Severity


def missing_findings(loaded: LoadedTable, profile: DatasetProfile, settings: AnalysisSettings) -> list[Finding]:
    frame = loaded.frame
    columns = user_columns(frame)
    findings: list[Finding] = []
    if not columns or frame.empty:
        return findings
    data = frame[columns]
    for column in profile.columns:
        if column.null_count == 0 or column.null_percentage < settings.high_missing_threshold:
            continue
        rows = rows_where(frame, data[column.name].isna())
        severity = Severity.high if column.null_percentage >= 0.5 else Severity.medium
        findings.append(
            build_finding(
                finding_id=slug("missing", column.name),
                category=FindingCategory.quality,
                severity=severity,
                title=f"{column.name} is missing in many rows",
                description=(
                    f"{column.null_count} of {profile.row_count} values in {column.name} are missing "
                    f"({column.null_percentage:.1%})."
                ),
                method="missing_rate",
                columns=[column.name],
                rows=rows,
                parameters={"high_missing_threshold": settings.high_missing_threshold},
                calculated_values={
                    "null_count": column.null_count,
                    "null_percentage": column.null_percentage,
                    "row_count": profile.row_count,
                },
                limitations=["A missing marker is only the configured set. Other placeholders can remain as text."],
                sample_size=profile.row_count,
                fingerprint=profile.fingerprint,
            )
        )
    empty_rows = data.isna().all(axis=1)
    if bool(empty_rows.any()):
        rows = rows_where(frame, empty_rows)
        findings.append(
            build_finding(
                finding_id="missing-entire-row",
                category=FindingCategory.quality,
                severity=Severity.high,
                title="Some rows are entirely missing",
                description=f"{len(rows)} loaded rows have no values in any column.",
                method="empty_row",
                columns=columns,
                rows=rows,
                parameters={},
                calculated_values={"empty_row_count": len(rows)},
                limitations=[],
                sample_size=profile.row_count,
                fingerprint=profile.fingerprint,
            )
        )
    findings.extend(_co_missing(frame, data, profile))
    return findings


def _co_missing(frame: pd.DataFrame, data: pd.DataFrame, profile: DatasetProfile) -> list[Finding]:
    nulls = data.isna()
    if nulls.sum().sum() == 0:
        return []
    signatures = nulls.apply(lambda row: tuple(nulls.columns[row.to_numpy()]), axis=1)
    findings: list[Finding] = []
    for signature, count in signatures.value_counts().items():
        if len(signature) < 2 or int(count) < 3:
            continue
        mask = signatures == signature
        rows = rows_where(frame, mask)
        names = list(signature)
        findings.append(
            build_finding(
                finding_id=slug("missing-together", *names),
                category=FindingCategory.quality,
                severity=Severity.medium,
                title="Missing values occur together",
                description=f"{int(count)} rows are missing {', '.join(names)} at the same time.",
                method="co_missing_pattern",
                columns=names,
                rows=rows,
                parameters={"minimum_rows": 3, "minimum_columns": 2},
                calculated_values={"row_count": int(count), "columns": names},
                limitations=["A shared pattern is not by itself a cause."],
                sample_size=profile.row_count,
                fingerprint=profile.fingerprint,
            )
        )
        if len(findings) >= 3:
            break
    return findings
