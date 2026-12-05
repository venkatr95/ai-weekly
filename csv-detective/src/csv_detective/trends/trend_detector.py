"""Time findings. Short history is reported as exploratory and is not called a trend."""

from __future__ import annotations

import pandas as pd

from csv_detective.config import AnalysisSettings
from csv_detective.findings.evidence_collector import slug
from csv_detective.findings.finding_builder import build_finding
from csv_detective.ingestion.csv_loader import LoadedTable, user_columns
from csv_detective.profiling.type_inference import numeric_series
from csv_detective.schemas.dataset import ColumnType, DatasetProfile
from csv_detective.schemas.finding import Finding, FindingCategory, Severity
from csv_detective.trends.change_detector import largest_change
from csv_detective.trends.date_detector import date_columns, parsed_dates
from csv_detective.trends.time_aggregator import aggregate, calendar_gaps, choose_frequency


def trend_findings(loaded: LoadedTable, profile: DatasetProfile, settings: AnalysisSettings) -> list[Finding]:
    names = set(user_columns(loaded.frame))
    findings: list[Finding] = []
    for name in date_columns(profile, settings):
        if name not in names:
            continue
        parsed, timezone_note = parsed_dates(loaded.frame[name])
        usable = parsed.dropna()
        if usable.empty:
            continue
        metric_name, metric = _metric(loaded.frame, profile, settings)
        frequency = choose_frequency(usable)
        totals = aggregate(parsed, metric, frequency)
        change = largest_change(totals)
        record_count = int(usable.shape[0])
        calculated = {
            "record_count": record_count,
            "distinct_timestamps": int(usable.nunique()),
            "earliest": usable.min().date().isoformat(),
            "latest": usable.max().date().isoformat(),
            "coverage_days": int((usable.max() - usable.min()).days),
            "frequency": frequency,
            "metric": metric_name or "row_count",
            "minimum_records_for_trend": settings.minimum_trend_records,
        }
        if change:
            calculated.update(change)
        limitations = [
            timezone_note,
            "A missing calendar date is not proof that an event should have been recorded.",
        ]
        gaps = calendar_gaps(parsed)
        if gaps:
            findings.append(
                build_finding(
                    finding_id=slug("date-gap", name),
                    category=FindingCategory.trend,
                    severity=Severity.informational,
                    title=f"{name} skips some days",
                    description=f"The median spacing in {name} is one day, and {len(gaps)} calendar days have no row.",
                    method="calendar_gap",
                    columns=[name],
                    rows=[],
                    parameters={"expected_spacing_days": 1},
                    calculated_values={"missing_dates": gaps, "shown": len(gaps)},
                    limitations=limitations,
                    sample_size=record_count,
                    fingerprint=profile.fingerprint,
                )
            )
        duplicate_times = parsed.duplicated(keep=False) & parsed.notna()
        if bool(duplicate_times.any()):
            from csv_detective.findings.evidence_collector import rows_where

            findings.append(
                build_finding(
                    finding_id=slug("duplicate-timestamp", name),
                    category=FindingCategory.trend,
                    severity=Severity.low,
                    title=f"{name} repeats timestamps",
                    description=f"{int(duplicate_times.sum())} rows share a timestamp with another row.",
                    method="duplicate_timestamp",
                    columns=[name],
                    rows=rows_where(loaded.frame, duplicate_times),
                    parameters={},
                    calculated_values={"repeated_timestamp_rows": int(duplicate_times.sum())},
                    limitations=limitations,
                    sample_size=record_count,
                    fingerprint=profile.fingerprint,
                )
            )
        if record_count < settings.minimum_trend_records:
            findings.append(
                build_finding(
                    finding_id=slug("short-history", name),
                    category=FindingCategory.trend,
                    severity=Severity.informational,
                    title="The history is too short for a trend conclusion",
                    description=(
                        f"Only {record_count} dated records are available in {name}. "
                        "Any time-based observation is exploratory, not a reliable long-term trend."
                    ),
                    method="insufficient_history",
                    columns=[name] + ([metric_name] if metric_name else []),
                    rows=[],
                    parameters={"minimum_records": settings.minimum_trend_records, "frequency": frequency},
                    calculated_values=calculated,
                    limitations=limitations,
                    sample_size=record_count,
                    fingerprint=profile.fingerprint,
                    explanation=(
                        f"There are {record_count} dated rows, which is below {settings.minimum_trend_records}. "
                        "Do not treat a rise or drop in this file as a stable trend."
                    ),
                )
            )
            continue
        if change and abs(float(change["absolute_change"])) > 0:
            direction = "increased" if change["absolute_change"] > 0 else "decreased"
            percent = change["percentage_change"]
            percent_text = "A percentage change is omitted because the earlier value is 0." if percent is None else f"The percentage change is {percent:.3f}."
            findings.append(
                build_finding(
                    finding_id=slug("period-change", name, metric_name or "rows"),
                    category=FindingCategory.trend,
                    severity=Severity.medium,
                    title=f"{metric_name or 'Row count'} {direction} between two periods",
                    description=(
                        f"From {change['from_period']} to {change['to_period']}, "
                        f"{metric_name or 'the row count'} went from {change['before']} to {change['after']}. {percent_text}"
                    ),
                    method="period_over_period",
                    columns=[name] + ([metric_name] if metric_name else []),
                    rows=[],
                    parameters={"frequency": frequency, "aggregation": "sum"},
                    calculated_values=calculated,
                    limitations=limitations + ["This is the largest absolute change in the aggregated series, not a fitted trend."],
                    sample_size=record_count,
                    fingerprint=profile.fingerprint,
                )
            )
        slope = _slope(totals)
        if slope is not None and len(totals.dropna()) >= settings.minimum_trend_records:
            direction = "increasing" if slope > 0 else "decreasing" if slope < 0 else "flat"
            findings.append(
                build_finding(
                    finding_id=slug("slope", name),
                    category=FindingCategory.trend,
                    severity=Severity.low,
                    title=f"The aggregated series is {direction}",
                    description=f"A straight line through the {frequency} totals has slope {slope:.6f} per period.",
                    method="linear_baseline",
                    columns=[name] + ([metric_name] if metric_name else []),
                    rows=[],
                    parameters={"frequency": frequency},
                    calculated_values={"slope_per_period": slope, "periods": int(totals.dropna().shape[0])},
                    limitations=["A straight line is a baseline. It is not a forecast and it is not seasonality."],
                    sample_size=record_count,
                    fingerprint=profile.fingerprint,
                )
            )
        span_days = int((usable.max() - usable.min()).days)
        if span_days < 730:
            findings.append(
                build_finding(
                    finding_id=slug("no-seasonality", name),
                    category=FindingCategory.trend,
                    severity=Severity.informational,
                    title="There is not enough history to assess seasonality",
                    description=f"{name} covers {span_days} days. Seasonal claims need at least two years.",
                    method="seasonality_gate",
                    columns=[name],
                    rows=[],
                    parameters={"minimum_days": 730},
                    calculated_values={"coverage_days": span_days},
                    limitations=["This says the check was not run. It does not say the series has no seasonality."],
                    sample_size=record_count,
                    fingerprint=profile.fingerprint,
                )
            )
    return findings


def _metric(frame: pd.DataFrame, profile: DatasetProfile, settings: AnalysisSettings) -> tuple[str | None, pd.Series | None]:
    names = user_columns(frame)
    if settings.target_column and settings.target_column in names:
        return settings.target_column, numeric_series(frame[settings.target_column])
    preferred = ("revenue", "amount", "sales", "total", "units")
    numeric_names = [column.name for column in profile.columns if column.inferred_type == ColumnType.numeric]
    for name in preferred:
        if name in numeric_names:
            return name, numeric_series(frame[name])
    if numeric_names:
        return numeric_names[0], numeric_series(frame[numeric_names[0]])
    return None, None


def _slope(series: pd.Series) -> float | None:
    clean = series.dropna()
    if len(clean) < 2:
        return None
    y = clean.to_numpy(dtype=float)
    x = pd.Series(range(len(y)), dtype=float)
    x_center = x - x.mean()
    denominator = float((x_center**2).sum())
    if denominator == 0:
        return None
    return float(((x_center * (y - y.mean())).sum()) / denominator)
