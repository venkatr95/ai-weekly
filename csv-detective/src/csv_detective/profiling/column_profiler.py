"""Profile one column from the values that were loaded."""

from __future__ import annotations

import pandas as pd

from csv_detective.config import SENSITIVE_NAME_PARTS, AnalysisSettings
from csv_detective.profiling.type_inference import infer_type, numeric_series
from csv_detective.schemas.dataset import ColumnProfile, ColumnType
from csv_detective.statistics.descriptive_stats import describe_numeric


def profile_column(series: pd.Series, name: str, settings: AnalysisSettings) -> ColumnProfile:
    row_count = int(len(series))
    null_count = int(series.isna().sum())
    null_percentage = (null_count / row_count) if row_count else 0.0
    override = settings.column_types.get(name)
    if settings.date_column == name:
        override = override or ColumnType.datetime.value
    inferred = infer_type(series, name, override)
    redacted = _is_redacted(name, settings)
    warnings: list[str] = []
    statistics = None
    top_values = None
    present = series.dropna()
    if inferred == ColumnType.numeric and not redacted:
        statistics = describe_numeric(numeric_series(series), null_count)
    elif inferred in {ColumnType.categorical, ColumnType.boolean, ColumnType.identifier} and not redacted:
        counts = present.astype(str).str.strip().value_counts().head(8)
        top_values = {str(key): int(value) for key, value in counts.items()}
    if redacted:
        warnings.append("Values from this column are omitted from the report.")
    return ColumnProfile(
        name=name,
        inferred_type=inferred,
        null_count=null_count,
        null_percentage=round(null_percentage, 6),
        unique_count=int(present.nunique(dropna=True)),
        statistics=statistics,
        top_values=top_values,
        warnings=warnings,
        redacted=redacted,
    )


def _is_redacted(name: str, settings: AnalysisSettings) -> bool:
    if name in settings.redact_columns:
        return True
    folded = name.casefold().replace("-", "_")
    return any(part in folded for part in SENSITIVE_NAME_PARTS)
