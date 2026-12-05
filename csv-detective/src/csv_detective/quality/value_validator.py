"""Range checks that run only with domain context, plus impossible dates and percentages."""

from __future__ import annotations

import re

import pandas as pd

from csv_detective.config import AnalysisSettings
from csv_detective.findings.evidence_collector import rows_where, slug
from csv_detective.findings.finding_builder import build_finding
from csv_detective.ingestion.csv_loader import LoadedTable, user_columns
from csv_detective.profiling.type_inference import numeric_series, parse_datetimes
from csv_detective.schemas.dataset import ColumnType, DatasetProfile
from csv_detective.schemas.finding import Finding, FindingCategory, Severity

_PERCENT = re.compile(r"percent|percentage|_pct$|^pct$", re.IGNORECASE)


def validation_findings(loaded: LoadedTable, profile: DatasetProfile, settings: AnalysisSettings) -> list[Finding]:
    frame = loaded.frame
    findings: list[Finding] = []
    types = {column.name: column.inferred_type for column in profile.columns}
    for name in user_columns(frame):
        if name in settings.non_negative_columns and types.get(name) == ColumnType.numeric:
            values = numeric_series(frame[name])
            mask = values.notna() & (values < 0)
            if bool(mask.any()):
                rows = rows_where(frame, mask)
                findings.append(
                    build_finding(
                        finding_id=slug("negative", name),
                        category=FindingCategory.quality,
                        severity=Severity.high,
                        title=f"{name} contains negative values",
                        description=f"{len(rows)} values in {name} are negative. This column was configured as non-negative.",
                        method="configured_non_negative",
                        columns=[name],
                        rows=rows,
                        parameters={"rule": "value < 0"},
                        calculated_values={"negative_count": len(rows)},
                        limitations=["The rule comes from the command options, not from the values themselves."],
                        sample_size=profile.row_count,
                        fingerprint=profile.fingerprint,
                    )
                )
        if _PERCENT.search(name) and types.get(name) == ColumnType.numeric:
            findings.extend(_percentages(frame, name, profile))
        if types.get(name) == ColumnType.datetime or settings.date_column == name:
            findings.extend(_dates(frame, name, profile))
    return findings


def _percentages(frame: pd.DataFrame, name: str, profile: DatasetProfile) -> list[Finding]:
    values = numeric_series(frame[name]).dropna()
    if values.empty:
        return []
    scale = "fraction" if float(values.max()) <= 1 and float(values.min()) >= 0 else "points"
    if scale == "fraction":
        mask = numeric_series(frame[name]).notna() & ((numeric_series(frame[name]) < 0) | (numeric_series(frame[name]) > 1))
        low, high = 0.0, 1.0
    else:
        parsed = numeric_series(frame[name])
        mask = parsed.notna() & ((parsed < 0) | (parsed > 100))
        low, high = 0.0, 100.0
    if not bool(mask.any()):
        return []
    rows = rows_where(frame, mask)
    return [
        build_finding(
            finding_id=slug("percent-range", name),
            category=FindingCategory.quality,
            severity=Severity.medium,
            title=f"{name} is outside the percentage range",
            description=f"{len(rows)} values in {name} fall outside {low:g} to {high:g}.",
            method="percentage_range",
            columns=[name],
            rows=rows,
            parameters={"low": low, "high": high, "scale": scale},
            calculated_values={"outside_count": len(rows)},
            limitations=["The scale is inferred from the column name and the observed values."],
            sample_size=profile.row_count,
            fingerprint=profile.fingerprint,
        )
    ]


def _dates(frame: pd.DataFrame, name: str, profile: DatasetProfile) -> list[Finding]:
    parsed = parse_datetimes(frame[name])
    years = parsed.dt.year
    impossible = parsed.notna() & ((years < 1900) | (years > 2100))
    if not bool(impossible.any()):
        return []
    rows = rows_where(frame, impossible)
    return [
        build_finding(
            finding_id=slug("impossible-date", name),
            category=FindingCategory.quality,
            severity=Severity.high,
            title=f"{name} has dates outside 1900-2100",
            description=f"{len(rows)} parsed values in {name} fall outside 1900 through 2100.",
            method="date_year_bounds",
            columns=[name],
            rows=rows,
            parameters={"minimum_year": 1900, "maximum_year": 2100},
            calculated_values={"outside_count": len(rows)},
            limitations=["Historical or far-future dates can be valid in some files."],
            sample_size=profile.row_count,
            fingerprint=profile.fingerprint,
        )
    ]
