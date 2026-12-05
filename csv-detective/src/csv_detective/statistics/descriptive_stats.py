"""Descriptive statistics. These describe the loaded values. They are not inference."""

from __future__ import annotations

import pandas as pd
from scipy.stats import skew

from csv_detective.numbers import as_float, plain


def describe_numeric(series: pd.Series, missing_count: int) -> dict:
    values = series.dropna().astype(float)
    count = int(values.shape[0])
    if count == 0:
        return {"count": 0, "missing_count": int(missing_count)}
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    minimum = float(values.min())
    maximum = float(values.max())
    std = float(values.std(ddof=1)) if count > 1 else None
    skewness = None
    if count > 2 and std not in (None, 0.0):
        skewness = as_float(skew(values.to_numpy(), bias=False))
    result = {
        "count": count,
        "missing_count": int(missing_count),
        "mean": float(values.mean()),
        "median": float(values.median()),
        "standard_deviation": std,
        "minimum": minimum,
        "maximum": maximum,
        "range": maximum - minimum,
        "q1": q1,
        "q3": q3,
        "iqr": q3 - q1,
        "skewness": skewness,
        "p05": float(values.quantile(0.05)),
        "p25": q1,
        "p50": float(values.quantile(0.50)),
        "p75": q3,
        "p95": float(values.quantile(0.95)),
        "zero_count": int((values == 0).sum()),
    }
    return plain(result)
