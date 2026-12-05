"""IQR, z-score, and modified z-score. A flagged value is unusual, not an error."""

from __future__ import annotations

from dataclasses import dataclass

import math

import pandas as pd

from csv_detective.config import LINE
from csv_detective.numbers import as_float


@dataclass
class OutlierResult:
    method: str
    parameters: dict
    calculated_values: dict
    rows: list[int]
    values: list[float]
    note: str = ""
    reliable: bool = True


def detect_outliers(series: pd.Series, lines: pd.Series, method: str, threshold: float) -> OutlierResult:
    values = pd.to_numeric(series, errors="coerce")
    paired = pd.DataFrame({"value": values, "line": lines}).dropna()
    count = int(len(paired))
    if method == "iqr":
        return _iqr(paired, threshold, count)
    if method == "zscore":
        return _zscore(paired, threshold, count)
    if method == "modified_zscore":
        return _modified_z(paired, threshold, count)
    raise ValueError(f"Unknown outlier method {method!r}.")


def _iqr(paired: pd.DataFrame, multiplier: float, count: int) -> OutlierResult:
    parameters = {"method": "iqr", "quantile_low": 0.25, "quantile_high": 0.75, "multiplier": multiplier}
    if count < 4:
        return OutlierResult("iqr", parameters, {"count": count}, [], [], "Fewer than 4 numeric values.", False)
    q1 = float(paired["value"].quantile(0.25))
    q3 = float(paired["value"].quantile(0.75))
    iqr = q3 - q1
    lower = q1 - multiplier * iqr
    upper = q3 + multiplier * iqr
    if iqr == 0:
        flagged = paired[paired["value"] != q1]
        note = "The interquartile range is 0. Only values different from that quartile were flagged, and the fence is not a spread estimate."
    else:
        flagged = paired[(paired["value"] < lower) | (paired["value"] > upper)]
        note = ""
    calculated = {
        "count": count,
        "q1": q1,
        "q3": q3,
        "iqr": iqr,
        "lower_bound": lower,
        "upper_bound": upper,
        "median": float(paired["value"].median()),
        "flagged_count": int(len(flagged)),
    }
    return _result("iqr", parameters, calculated, flagged, note, True)


def _zscore(paired: pd.DataFrame, threshold: float, count: int) -> OutlierResult:
    parameters = {"method": "zscore", "threshold": threshold, "standard_deviation": "sample, ddof=1"}
    if count < 3:
        return OutlierResult("zscore", parameters, {"count": count}, [], [], "Fewer than 3 numeric values.", False)
    maximum_abs = (count - 1) / math.sqrt(count)
    if maximum_abs <= threshold:
        return OutlierResult(
            "zscore",
            parameters,
            {"count": count, "maximum_abs_zscore": maximum_abs, "threshold": threshold},
            [],
            [],
            (
                f"With {count} values, no point can have a sample z-score above {maximum_abs:.3f}. "
                f"The threshold is {threshold:g}, so this method cannot flag a value."
            ),
            False,
        )
    mean = float(paired["value"].mean())
    std = float(paired["value"].std(ddof=1))
    if std == 0:
        return OutlierResult(
            "zscore",
            parameters,
            {"count": count, "mean": mean, "standard_deviation": 0.0},
            [],
            [],
            "The standard deviation is 0, so a z-score is undefined.",
            False,
        )
    scored = paired.copy()
    scored["score"] = (scored["value"] - mean) / std
    flagged = scored[scored["score"].abs() > threshold]
    calculated = {
        "count": count,
        "mean": mean,
        "standard_deviation": std,
        "threshold": threshold,
        "median": float(paired["value"].median()),
        "flagged_count": int(len(flagged)),
    }
    return _result("zscore", parameters, calculated, flagged, "", True, score_column="score")


def _modified_z(paired: pd.DataFrame, threshold: float, count: int) -> OutlierResult:
    parameters = {"method": "modified_zscore", "threshold": threshold, "consistency_constant": 0.6745}
    if count < 4:
        return OutlierResult(
            "modified_zscore", parameters, {"count": count}, [], [], "Fewer than 4 numeric values.", False
        )
    median = float(paired["value"].median())
    mad = float((paired["value"] - median).abs().median())
    if mad == 0:
        return OutlierResult(
            "modified_zscore",
            parameters,
            {"count": count, "median": median, "mad": 0.0},
            [],
            [],
            "The median absolute deviation is 0, so a modified z-score is undefined.",
            False,
        )
    scored = paired.copy()
    scored["score"] = 0.6745 * (scored["value"] - median) / mad
    flagged = scored[scored["score"].abs() > threshold]
    calculated = {
        "count": count,
        "median": median,
        "mad": mad,
        "threshold": threshold,
        "consistency_constant": 0.6745,
        "flagged_count": int(len(flagged)),
    }
    return _result("modified_zscore", parameters, calculated, flagged, "", True, score_column="score")


def _result(
    method: str,
    parameters: dict,
    calculated: dict,
    flagged: pd.DataFrame,
    note: str,
    reliable: bool,
    score_column: str | None = None,
) -> OutlierResult:
    rows = [int(item) for item in flagged["line"].tolist()]
    values = [float(item) for item in flagged["value"].tolist()]
    if score_column and score_column in flagged.columns:
        calculated["flagged_scores"] = [as_float(item) for item in flagged[score_column].tolist()]
    calculated["flagged_values"] = values
    calculated["flagged_rows"] = rows
    return OutlierResult(method, parameters, calculated, rows, values, note, reliable)


def line_series(frame: pd.DataFrame) -> pd.Series:
    return frame[LINE]
