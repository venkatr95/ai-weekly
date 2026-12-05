"""Aggregate a metric into a regular period."""

from __future__ import annotations

import pandas as pd


def choose_frequency(dates: pd.Series) -> str:
    usable = dates.dropna()
    if usable.empty:
        return "D"
    span_days = int((usable.max() - usable.min()).days)
    if span_days <= 21:
        return "D"
    if span_days <= 120:
        return "W-MON"
    if span_days <= 800:
        return "MS"
    return "YS"


def aggregate(dates: pd.Series, values: pd.Series | None, frequency: str) -> pd.Series:
    frame = pd.DataFrame({"date": dates, "value": 1 if values is None else values})
    frame = frame.dropna(subset=["date"])
    if values is None:
        grouped = frame.groupby(pd.Grouper(key="date", freq=frequency))["value"].sum()
    else:
        frame = frame.dropna(subset=["value"])
        grouped = frame.groupby(pd.Grouper(key="date", freq=frequency))["value"].sum()
    return grouped[grouped.notna()]


def calendar_gaps(dates: pd.Series) -> list[str]:
    days = dates.dropna().dt.floor("D").drop_duplicates().sort_values()
    if len(days) < 3:
        return []
    gaps = days.diff().dt.days.dropna()
    if gaps.empty or float(gaps.median()) != 1.0:
        return []
    missing: list[str] = []
    previous = None
    for current in days.tolist():
        if previous is not None:
            span = (current - previous).days
            if span > 1:
                for offset in range(1, span):
                    missing.append((previous + pd.Timedelta(days=offset)).date().isoformat())
                    if len(missing) >= 10:
                        return missing
        previous = current
    return missing
