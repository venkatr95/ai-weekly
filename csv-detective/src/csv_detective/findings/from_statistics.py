"""Turn numeric calculations into findings. The calculations live in statistics/."""

from __future__ import annotations

import pandas as pd

from csv_detective.config import LINE, AnalysisSettings
from csv_detective.findings.evidence_collector import slug
from csv_detective.findings.finding_builder import build_finding
from csv_detective.ingestion.csv_loader import LoadedTable, user_columns
from csv_detective.profiling.type_inference import numeric_series
from csv_detective.schemas.dataset import ColumnType, DatasetProfile
from csv_detective.schemas.finding import Finding, FindingCategory, Severity
from csv_detective.statistics.correlation_analyzer import numeric_correlations
from csv_detective.statistics.distribution_analyzer import concentrated_value, distribution_notes
from csv_detective.statistics.outlier_detector import detect_outliers

_NOT_AN_ERROR = "An outlier is not a data error. It is a value outside the chosen fence."
_NO_CAUSE = "Correlation does not establish causation."


def outlier_findings(loaded: LoadedTable, profile: DatasetProfile, settings: AnalysisSettings) -> list[Finding]:
    frame = loaded.frame
    methods = ["iqr", "zscore", "modified_zscore"] if settings.outlier_method == "all" else [settings.outlier_method]
    findings: list[Finding] = []
    numeric_names = [column.name for column in profile.columns if column.inferred_type == ColumnType.numeric and not column.redacted]
    flagged_columns: set[str] = set()
    by_column: dict[str, dict[str, set[int]]] = {}
    for name in numeric_names:
        series = numeric_series(frame[name])
        by_column[name] = {}
        for method in methods:
            result = detect_outliers(series, frame[LINE], method, settings.threshold_for(method))
            by_column[name][method] = set(result.rows)
            if not result.reliable:
                findings.append(
                    build_finding(
                        finding_id=slug("outlier-skipped", name, method),
                        category=FindingCategory.outlier,
                        severity=Severity.informational,
                        title=f"{method} was not applied to {name}",
                        description=result.note,
                        method=method,
                        columns=[name],
                        rows=[],
                        parameters=result.parameters,
                        calculated_values=result.calculated_values,
                        limitations=[result.note, _NOT_AN_ERROR],
                        sample_size=int(result.calculated_values.get("count") or 0),
                        fingerprint=profile.fingerprint,
                    )
                )
                continue
            if not result.rows:
                if result.note:
                    findings.append(
                        build_finding(
                            finding_id=slug("outlier-note", name, method),
                            category=FindingCategory.outlier,
                            severity=Severity.informational,
                            title=f"{method} has no spread estimate for {name}",
                            description=result.note,
                            method=method,
                            columns=[name],
                            rows=[],
                            parameters=result.parameters,
                            calculated_values=result.calculated_values,
                            limitations=[result.note, _NOT_AN_ERROR],
                            sample_size=int(result.calculated_values.get("count") or 0),
                            fingerprint=profile.fingerprint,
                        )
                    )
                continue
            flagged_columns.add(name)
            median = result.calculated_values.get("median")
            value = result.values[0]
            row = result.rows[0]
            deviation = None
            if isinstance(median, (int, float)) and median not in (0, 0.0):
                deviation = abs(float(value) / float(median))
            severity = Severity.high if deviation is not None and deviation >= 5 else Severity.medium
            calculated = dict(result.calculated_values)
            if deviation is not None:
                calculated["deviation_ratio"] = deviation
            limitations = [_NOT_AN_ERROR]
            if result.note:
                limitations.append(result.note)
            if int(calculated.get("count") or 0) < 30:
                limitations.append("The column has a small number of values, so the fence is descriptive of this file only.")
            title = f"Unusual {name} value"
            description = (
                f"Row {row} has {name} {value}. The median is {median}. "
                f"The {method} check flagged {len(result.rows)} value(s)."
            )
            findings.append(
                build_finding(
                    finding_id=slug("outlier", name, method),
                    category=FindingCategory.outlier,
                    severity=severity,
                    title=title,
                    description=description,
                    method=method,
                    columns=[name],
                    rows=result.rows,
                    parameters=result.parameters,
                    calculated_values=calculated,
                    limitations=limitations,
                    sample_size=int(calculated.get("count") or 0),
                    fingerprint=profile.fingerprint,
                    explanation=(
                        f"The value {value} on row {row} is outside the {method} bounds calculated for {name}. "
                        f"The median of the analyzed values is {median}. This may be a real spike or a recording problem. "
                        "It is not automatically an error."
                    ),
                )
            )
        if len(methods) > 1:
            sets = [rows for rows in by_column[name].values() if rows]
            if sets and not all(item == sets[0] for item in by_column[name].values()):
                findings.append(
                    build_finding(
                        finding_id=slug("outlier-disagreement", name),
                        category=FindingCategory.outlier,
                        severity=Severity.informational,
                        title=f"Outlier methods disagree on {name}",
                        description="The selected methods do not flag the same rows.",
                        method="method_disagreement",
                        columns=[name],
                        rows=sorted(set().union(*by_column[name].values())),
                        parameters={"methods": methods},
                        calculated_values={method: sorted(rows) for method, rows in by_column[name].items()},
                        limitations=[_NOT_AN_ERROR, "Disagreement is reported instead of picking one method quietly."],
                        sample_size=profile.row_count,
                        fingerprint=profile.fingerprint,
                    )
                )
    findings.extend(_distribution(frame, profile, flagged_columns))
    return findings


def _distribution(frame: pd.DataFrame, profile: DatasetProfile, flagged: set[str]) -> list[Finding]:
    findings: list[Finding] = []
    for column in profile.columns:
        if column.inferred_type != ColumnType.numeric or column.redacted or column.statistics is None:
            continue
        if column.name in flagged:
            continue
        notes = distribution_notes(column.statistics, column.statistics.get("count") or 0)
        if "many_zeros" in notes:
            findings.append(
                build_finding(
                    finding_id=slug("zeros", column.name),
                    category=FindingCategory.distribution,
                    severity=Severity.low,
                    title=f"{column.name} contains many zeros",
                    description=f"{column.statistics.get('zero_count')} values in {column.name} are zero.",
                    method="zero_share",
                    columns=[column.name],
                    rows=[],
                    parameters={"share_threshold": 0.2},
                    calculated_values={"zero_count": column.statistics.get("zero_count"), "count": column.statistics.get("count")},
                    limitations=["A zero can be a real measurement."],
                    sample_size=int(column.statistics.get("count") or 0),
                    fingerprint=profile.fingerprint,
                )
            )
        concentrated = concentrated_value(numeric_series(frame[column.name]))
        if concentrated is not None:
            label, share = concentrated
            findings.append(
                build_finding(
                    finding_id=slug("concentrated", column.name),
                    category=FindingCategory.distribution,
                    severity=Severity.informational,
                    title=f"{column.name} is concentrated on one value",
                    description=f"The value {label} accounts for {share:.1%} of non-missing {column.name} values.",
                    method="concentration",
                    columns=[column.name],
                    rows=[],
                    parameters={"share_threshold": 0.8},
                    calculated_values={"value": label, "share": share},
                    limitations=["Concentration describes this file. It is not a data error."],
                    sample_size=int(column.statistics.get("count") or 0),
                    fingerprint=profile.fingerprint,
                )
            )
    return findings


def relationship_findings(loaded: LoadedTable, profile: DatasetProfile, settings: AnalysisSettings) -> list[Finding]:
    frame = loaded.frame
    numeric_names = [column.name for column in profile.columns if column.inferred_type == ColumnType.numeric and not column.redacted]
    hits = numeric_correlations(frame, numeric_names, settings.correlation_threshold, settings.target_column)
    findings: list[Finding] = []
    for hit in hits:
        calculated = {
            "coefficient": hit.coefficient,
            "spearman": hit.spearman,
            "sample_size": hit.sample_size,
            "missing_pairs": hit.missing_pairs,
            "constant_ratio": hit.constant_ratio,
        }
        ratio_sentence = ""
        if hit.constant_ratio is not None:
            ratio_sentence = f" In this file, {hit.right} / {hit.left} equals {hit.constant_ratio:g} wherever {hit.left} is not zero."
        findings.append(
            build_finding(
                finding_id=slug("correlation", hit.left, hit.right, hit.method),
                category=FindingCategory.relationship,
                severity=Severity.medium if abs(hit.coefficient) >= 0.9 else Severity.low,
                title=f"{hit.left} and {hit.right} move together",
                description=(
                    f"The {hit.method} correlation between {hit.left} and {hit.right} is {hit.coefficient:.6f} "
                    f"on {hit.sample_size} complete pairs.{ratio_sentence}"
                ),
                method=hit.method,
                columns=[hit.left, hit.right],
                rows=[],
                parameters={
                    "threshold": settings.correlation_threshold,
                    "missing_handling": "pairwise complete",
                },
                calculated_values=calculated,
                limitations=[
                    _NO_CAUSE,
                    "The coefficient describes the rows in this analysis. It is not a population estimate.",
                ],
                sample_size=hit.sample_size,
                fingerprint=profile.fingerprint,
                missing_treatment="Pairs with a missing value in either column were excluded.",
                explanation=(
                    f"{hit.left} and {hit.right} have a {hit.method} correlation of {hit.coefficient:.6f} "
                    f"on {hit.sample_size} pairs.{ratio_sentence} "
                    "That pattern is consistent with a fixed relationship in this file. It does not show that one column causes the other."
                ),
            )
        )
    findings.extend(_grouped(frame, profile, settings))
    return findings


def _grouped(frame: pd.DataFrame, profile: DatasetProfile, settings: AnalysisSettings) -> list[Finding]:
    if not settings.group_column or settings.group_column not in frame.columns:
        return []
    target = settings.target_column
    if target is None or target not in frame.columns:
        return []
    values = numeric_series(frame[target])
    grouped = pd.DataFrame({"group": frame[settings.group_column], "value": values, "line": frame[LINE]}).dropna()
    if grouped.empty or grouped["group"].nunique() < 2:
        return []
    means = grouped.groupby("group")["value"].mean()
    counts = grouped.groupby("group")["value"].count()
    eligible = means[counts >= 2]
    if len(eligible) < 2:
        return []
    low = float(eligible.min())
    high = float(eligible.max())
    if low == 0 or high < low * 2:
        return []
    return [
        build_finding(
            finding_id=slug("grouped", target, settings.group_column),
            category=FindingCategory.relationship,
            severity=Severity.low,
            title=f"Average {target} differs by {settings.group_column}",
            description=(
                f"The lowest group mean of {target} is {low:.6f} and the highest is {high:.6f}."
            ),
            method="grouped_mean",
            columns=[target, settings.group_column],
            rows=[],
            parameters={"minimum_group_size": 2, "ratio_gate": 2},
            calculated_values={
                "lowest_mean": low,
                "highest_mean": high,
                "group_means": {str(key): float(value) for key, value in eligible.items()},
            },
            limitations=[_NO_CAUSE, "Group sizes can make a mean look different without a meaningful change."],
            sample_size=int(grouped.shape[0]),
            fingerprint=profile.fingerprint,
        )
    ]
