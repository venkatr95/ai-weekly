"""Frequencies for categorical columns."""

from __future__ import annotations

import pandas as pd


def frequency_table(series: pd.Series, limit: int = 8) -> dict[str, int]:
    present = series.dropna().astype(str).str.strip()
    present = present[present != ""]
    counts = present.value_counts().head(limit)
    return {str(key): int(value) for key, value in counts.items()}


def rare_labels(series: pd.Series, threshold: float) -> list[tuple[str, int, float]]:
    present = series.dropna().astype(str).str.strip()
    present = present[present != ""]
    if present.empty:
        return []
    counts = present.value_counts()
    total = int(counts.sum())
    rare: list[tuple[str, int, float]] = []
    for label, count in counts.items():
        share = count / total
        if share < threshold:
            rare.append((str(label), int(count), float(share)))
    return rare


def whitespace_mask(series: pd.Series) -> pd.Series:
    text = series.dropna().astype(str)
    return text.str.strip() != text


def empty_text_count(series: pd.Series) -> int:
    text = series.dropna().astype(str)
    return int(text.str.strip().eq("").sum())
