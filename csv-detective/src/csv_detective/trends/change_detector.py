"""The largest period-to-period change. This is a baseline, not a change-point model."""

from __future__ import annotations

import pandas as pd

from csv_detective.numbers import as_float


def largest_change(series: pd.Series) -> dict | None:
    clean = series.dropna()
    if len(clean) < 2:
        return None
    changes = clean.diff().dropna()
    if changes.empty:
        return None
    position = changes.abs().idxmax()
    absolute = float(changes.loc[position])
    previous_positions = clean.index[clean.index < position]
    if len(previous_positions) == 0:
        return None
    previous = previous_positions[-1]
    before = float(clean.loc[previous])
    after = float(clean.loc[position])
    percent = None
    if before != 0:
        percent = (after - before) / abs(before)
    return {
        "from_period": _label(previous),
        "to_period": _label(position),
        "before": before,
        "after": after,
        "absolute_change": absolute,
        "percentage_change": as_float(percent) if percent is not None else None,
    }


def _label(value: object) -> str:
    if isinstance(value, pd.Timestamp):
        return value.date().isoformat()
    return str(value)
