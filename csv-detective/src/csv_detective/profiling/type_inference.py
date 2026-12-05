"""Infer one column type. A caller can override the result."""

from __future__ import annotations

import pandas as pd

from csv_detective.profiling.identifier_detector import is_identifier, name_looks_like_identifier
from csv_detective.schemas.dataset import ColumnType

_BOOL_WORDS = {"true", "false", "yes", "no", "y", "n"}
_BOOL_BITS = {"0", "1", "true", "false", "yes", "no", "y", "n"}


def infer_type(series: pd.Series, name: str, override: str | None = None) -> ColumnType:
    if override:
        try:
            return ColumnType(override)
        except ValueError as exc:
            known = ", ".join(item.value for item in ColumnType)
            raise ValueError(f"Unknown column type {override!r} for {name}. Known types: {known}.") from exc
    values = series.dropna()
    if values.empty:
        return ColumnType.unknown
    text = values.astype(str).str.strip()
    if _is_boolean(text, name):
        return ColumnType.boolean
    if name_looks_like_identifier(name) or is_identifier(name, values, len(values)):
        return ColumnType.identifier
    if _date_ratio(text) >= 0.8:
        return ColumnType.datetime
    numeric = pd.to_numeric(text.str.replace(",", "", regex=False), errors="coerce")
    if float(numeric.notna().mean()) >= 0.8:
        return ColumnType.numeric
    unique_ratio = text.nunique(dropna=True) / len(text)
    average_length = float(text.str.len().mean())
    if text.nunique(dropna=True) <= 30 or unique_ratio <= 0.5:
        return ColumnType.categorical
    if average_length >= 40 or unique_ratio > 0.9:
        return ColumnType.text
    return ColumnType.categorical


def parse_datetimes(series: pd.Series) -> pd.Series:
    text = series.map(lambda value: pd.NA if pd.isna(value) else str(value).strip())
    try:
        parsed = pd.to_datetime(text, errors="coerce", format="mixed")
    except (TypeError, ValueError):
        parsed = pd.to_datetime(text, errors="coerce")
    return parsed


def numeric_series(series: pd.Series) -> pd.Series:
    text = series.map(lambda value: pd.NA if pd.isna(value) else str(value).strip().replace(",", ""))
    return pd.to_numeric(text, errors="coerce")


def _is_boolean(text: pd.Series, name: str) -> bool:
    folded = set(text.str.casefold().unique())
    if not folded:
        return False
    if folded <= _BOOL_WORDS:
        return True
    if name.casefold().startswith("is_") or name.casefold().endswith("_flag"):
        return folded <= _BOOL_BITS
    return False


def _date_ratio(text: pd.Series) -> float:
    # Bare numbers are not dates. 100 is not a timestamp.
    dated = text[text.str.contains(r"[-/]", regex=True)]
    if dated.empty:
        return 0.0
    parsed = parse_datetimes(dated)
    plausible = parsed.dropna()
    if plausible.empty:
        return 0.0
    years_ok = ((plausible.dt.year >= 1900) & (plausible.dt.year <= 2100)).mean()
    if float(years_ok) < 0.8:
        return 0.0
    return float(parsed.notna().sum()) / float(len(text))
