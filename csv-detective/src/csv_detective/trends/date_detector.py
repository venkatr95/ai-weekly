"""Find date columns and parse them without inventing a timezone."""

from __future__ import annotations

import pandas as pd

from csv_detective.config import AnalysisSettings
from csv_detective.profiling.type_inference import parse_datetimes
from csv_detective.schemas.dataset import ColumnType, DatasetProfile


def date_columns(profile: DatasetProfile, settings: AnalysisSettings) -> list[str]:
    if settings.date_column:
        return [settings.date_column]
    return [column.name for column in profile.columns if column.inferred_type == ColumnType.datetime]


def parsed_dates(series: pd.Series) -> tuple[pd.Series, str]:
    parsed = parse_datetimes(series)
    note = "Naive timestamps were left naive. Timezone-aware timestamps were converted to UTC."
    if getattr(parsed.dt, "tz", None) is not None:
        parsed = parsed.dt.tz_convert("UTC")
        return parsed, note
    aware = parsed.map(_is_aware)
    if bool(aware.fillna(False).any()):
        parsed = parsed.map(_to_utc)
        return parsed, note + " The column mixed aware and naive values, so intervals can be wrong."
    return parsed, "Timestamps are naive. No timezone was assumed."


def _is_aware(value: object) -> bool:
    return isinstance(value, pd.Timestamp) and value.tzinfo is not None


def _to_utc(value: object) -> object:
    if not isinstance(value, pd.Timestamp) or pd.isna(value):
        return value
    if value.tzinfo is None:
        return value
    return value.tz_convert("UTC")
