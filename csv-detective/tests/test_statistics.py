"""IQR, z-score, modified z-score, and correlation."""

import pandas as pd

from csv_detective.statistics.correlation_analyzer import numeric_correlations
from csv_detective.statistics.outlier_detector import detect_outliers


def test_iqr_flags_only_the_extreme_value() -> None:
    values = pd.Series([10, 12, 8, 9, 11, 10, 100, 9], dtype=float)
    lines = pd.Series([2, 3, 4, 5, 6, 7, 8, 9])
    result = detect_outliers(values, lines, "iqr", 1.5)
    assert result.rows == [8]
    assert result.calculated_values["median"] == 10
    assert result.values == [100]


def test_zscore_and_modified_zscore_flag_the_same_spike() -> None:
    values = pd.Series([1, 2, 1, 2, 1, 2, 1, 50], dtype=float)
    lines = pd.Series(range(2, 10))
    blocked = detect_outliers(values, lines, "zscore", 3)
    assert blocked.rows == []
    assert blocked.reliable is False
    z_rows = detect_outliers(values, lines, "zscore", 2).rows
    modified_rows = detect_outliers(values, lines, "modified_zscore", 3.5).rows
    assert z_rows == [9]
    assert modified_rows == [9]


def test_zero_variance_does_not_emit_a_zscore() -> None:
    values = pd.Series([5.0] * 12)
    lines = pd.Series(range(2, 14))
    result = detect_outliers(values, lines, "zscore", 3)
    assert result.rows == []
    assert result.reliable is False
    assert "undefined" in result.note


def test_pearson_on_a_constant_ratio() -> None:
    frame = pd.DataFrame({"units": [10, 12, 8, 9, 11], "revenue": [100, 120, 80, 90, 110]})
    hits = numeric_correlations(frame, ["units", "revenue"], 0.7, None)
    assert hits[0].method == "pearson"
    assert hits[0].coefficient == 1
    assert hits[0].constant_ratio == 10
