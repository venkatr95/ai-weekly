"""Distribution notes that stay descriptive. Outlier columns are left to the outlier findings."""

from __future__ import annotations

import pandas as pd

from csv_detective.numbers import as_float


def distribution_notes(statistics: dict, sample_size: int) -> list[str]:
    notes: list[str] = []
    std = as_float(statistics.get("standard_deviation"))
    mean = as_float(statistics.get("mean"))
    skewness = as_float(statistics.get("skewness"))
    zero_count = statistics.get("zero_count") or 0
    count = statistics.get("count") or 0
    if mean not in (None, 0.0) and std is not None and abs(std / mean) > 1 and sample_size >= 8:
        notes.append("high_variability")
    if skewness is not None and abs(skewness) > 1:
        notes.append("skewed")
    if count and zero_count / count >= 0.2 and zero_count != count:
        notes.append("many_zeros")
    return notes


def concentrated_value(series: pd.Series) -> tuple[str, float] | None:
    values = series.dropna()
    if values.empty:
        return None
    counts = values.astype(str).value_counts(normalize=True)
    share = float(counts.iloc[0])
    if share >= 0.8:
        return str(counts.index[0]), share
    return None
