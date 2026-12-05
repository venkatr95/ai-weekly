"""Cells that do not match the type inferred for their column."""

from __future__ import annotations

from csv_detective.config import AnalysisSettings
from csv_detective.findings.evidence_collector import rows_where, slug
from csv_detective.findings.finding_builder import build_finding
from csv_detective.ingestion.csv_loader import LoadedTable, user_columns
from csv_detective.profiling.type_inference import numeric_series, parse_datetimes
from csv_detective.schemas.dataset import ColumnType, DatasetProfile
from csv_detective.schemas.finding import Finding, FindingCategory, Severity


def type_findings(loaded: LoadedTable, profile: DatasetProfile, settings: AnalysisSettings) -> list[Finding]:
    frame = loaded.frame
    columns = user_columns(frame)
    findings: list[Finding] = []
    by_name = {column.name: column for column in profile.columns}
    for name in columns:
        profile_column = by_name[name]
        series = frame[name]
        present = series.notna()
        method = "type_parse_failure"
        expected = profile_column.inferred_type.value
        if profile_column.inferred_type == ColumnType.numeric:
            parsed = numeric_series(series)
            bad = present & parsed.isna()
        elif profile_column.inferred_type == ColumnType.datetime or settings.date_column == name:
            parsed_dates = parse_datetimes(series)
            bad = present & parsed_dates.isna()
        else:
            parsed = numeric_series(series)
            present_count = int(present.sum())
            parsed_count = int((present & parsed.notna()).sum())
            ratio = (parsed_count / present_count) if present_count else 0.0
            if not 0.2 <= ratio < 0.8:
                continue
            bad = present & parsed.isna()
            method = "mixed_type"
            expected = "numeric"
        if not bool(bad.any()):
            continue
        rows = rows_where(frame, bad)
        findings.append(
            build_finding(
                finding_id=slug("type", name),
                category=FindingCategory.quality,
                severity=Severity.medium,
                title=f"{name} mixes values that do not parse",
                description=f"{len(rows)} non-missing values in {name} do not parse as {expected}.",
                method=method,
                columns=[name],
                rows=rows,
                parameters={"inferred_type": profile_column.inferred_type.value, "checked_as": expected},
                calculated_values={"failed_parse_count": len(rows), "non_missing_count": int(present.sum())},
                limitations=["A parse failure can be a placeholder, a unit suffix, or a different format."],
                sample_size=profile.row_count,
                fingerprint=profile.fingerprint,
            )
        )
    return findings
