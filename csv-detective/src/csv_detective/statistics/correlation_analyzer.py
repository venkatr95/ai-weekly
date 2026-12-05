"""Pairwise correlations. A coefficient is not a cause."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from csv_detective.numbers import as_float
from csv_detective.profiling.type_inference import numeric_series


@dataclass
class CorrelationHit:
    left: str
    right: str
    method: str
    coefficient: float
    spearman: float | None
    sample_size: int
    constant_ratio: float | None
    missing_pairs: int


def numeric_correlations(
    frame: pd.DataFrame,
    columns: list[str],
    threshold: float,
    target: str | None,
) -> list[CorrelationHit]:
    hits: list[CorrelationHit] = []
    usable = []
    for name in columns:
        series = numeric_series(frame[name])
        if series.dropna().nunique() < 2:
            continue
        usable.append((name, series))
    for index, (left, left_values) in enumerate(usable):
        for right, right_values in usable[index + 1 :]:
            paired = pd.DataFrame({"left": left_values, "right": right_values}).dropna()
            if len(paired) < 5:
                continue
            pearson = as_float(paired["left"].corr(paired["right"], method="pearson"))
            spearman = as_float(paired["left"].corr(paired["right"], method="spearman"))
            chosen, coefficient = _choose(pearson, spearman, threshold)
            if chosen is None or coefficient is None:
                continue
            ratio = _constant_ratio(paired["left"], paired["right"])
            hits.append(
                CorrelationHit(
                    left=left,
                    right=right,
                    method=chosen,
                    coefficient=coefficient,
                    spearman=spearman,
                    sample_size=int(len(paired)),
                    constant_ratio=ratio,
                    missing_pairs=int(len(frame) - len(paired)),
                )
            )
    hits.sort(key=lambda item: (_target_rank(item, target), -abs(item.coefficient)))
    return hits[:5]


def _choose(pearson: float | None, spearman: float | None, threshold: float) -> tuple[str | None, float | None]:
    pearson_ok = pearson is not None and abs(pearson) >= threshold
    spearman_ok = spearman is not None and abs(spearman) >= threshold
    if pearson_ok:
        return "pearson", pearson
    if spearman_ok:
        return "spearman", spearman
    return None, None


def _constant_ratio(left: pd.Series, right: pd.Series) -> float | None:
    ratios: list[float] = []
    for numerator, denominator in zip(right.tolist(), left.tolist(), strict=True):
        if denominator == 0:
            continue
        ratios.append(float(numerator) / float(denominator))
    if len(ratios) < 2:
        return None
    first = ratios[0]
    if all(abs(item - first) <= 1e-6 * max(1.0, abs(first)) for item in ratios):
        return first
    return None


def _target_rank(hit: CorrelationHit, target: str | None) -> int:
    if target and target in {hit.left, hit.right}:
        return 0
    return 1
