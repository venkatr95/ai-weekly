"""Case, whitespace, and near-duplicate category labels."""

from __future__ import annotations

from difflib import SequenceMatcher

import pandas as pd

from csv_detective.config import AnalysisSettings
from csv_detective.findings.evidence_collector import rows_where, slug
from csv_detective.findings.finding_builder import build_finding
from csv_detective.ingestion.csv_loader import LoadedTable, user_columns
from csv_detective.schemas.dataset import ColumnType, DatasetProfile
from csv_detective.schemas.finding import Finding, FindingCategory, Severity
from csv_detective.statistics.categorical_analyzer import empty_text_count, rare_labels


def category_findings(loaded: LoadedTable, profile: DatasetProfile, settings: AnalysisSettings) -> list[Finding]:
    frame = loaded.frame
    findings: list[Finding] = []
    names = {
        column.name
        for column in profile.columns
        if column.inferred_type in {ColumnType.categorical, ColumnType.boolean, ColumnType.text}
    }
    if settings.group_column:
        names.add(settings.group_column)
    for name in user_columns(frame):
        if name not in names:
            continue
        series = frame[name]
        findings.extend(_surface_forms(frame, series, name, profile))
        findings.extend(_rare(frame, series, name, profile, settings))
        empty = empty_text_count(series)
        if empty:
            mask = series.notna() & series.astype(str).str.strip().eq("")
            findings.append(
                build_finding(
                    finding_id=slug("blank", name),
                    category=FindingCategory.categorical,
                    severity=Severity.low,
                    title=f"{name} has blank text",
                    description=f"{empty} values in {name} are empty or whitespace only. They were not counted as categories.",
                    method="blank_text",
                    columns=[name],
                    rows=rows_where(frame, mask),
                    parameters={},
                    calculated_values={"blank_count": empty},
                    limitations=[],
                    sample_size=profile.row_count,
                    fingerprint=profile.fingerprint,
                )
            )
    return findings


def _surface_forms(frame: pd.DataFrame, series: pd.Series, name: str, profile: DatasetProfile) -> list[Finding]:
    present = series.dropna().astype(str)
    if present.empty:
        return []
    findings: list[Finding] = []
    stripped = present.str.strip()
    whitespace = present.index[stripped != present]
    if len(whitespace):
        mask = pd.Series(False, index=frame.index)
        mask.loc[whitespace] = True
        findings.append(
            build_finding(
                finding_id=slug("whitespace", name),
                category=FindingCategory.categorical,
                severity=Severity.low,
                title=f"{name} has extra whitespace",
                description=f"{len(whitespace)} values in {name} change when leading or trailing spaces are removed.",
                method="category_whitespace",
                columns=[name],
                rows=rows_where(frame, mask),
                parameters={},
                calculated_values={"whitespace_count": int(len(whitespace))},
                limitations=[],
                sample_size=profile.row_count,
                fingerprint=profile.fingerprint,
            )
        )
    folded = stripped.str.casefold()
    groups: dict[str, set[str]] = {}
    for label, key in zip(stripped.tolist(), folded.tolist(), strict=True):
        groups.setdefault(key, set()).add(label)
    variants = {key: labels for key, labels in groups.items() if len(labels) > 1}
    if variants:
        mask = series.notna() & series.astype(str).str.strip().str.casefold().isin(variants)
        label_list = sorted(label for labels in variants.values() for label in labels)
        findings.append(
            build_finding(
                finding_id=slug("category-case", name),
                category=FindingCategory.categorical,
                severity=Severity.medium,
                title=f"{name} uses different capitalization",
                description=f"{name} contains labels that match after case folding: {', '.join(label_list)}.",
                method="category_case",
                columns=[name],
                rows=rows_where(frame, mask),
                parameters={},
                calculated_values={"variant_groups": len(variants), "labels": label_list},
                limitations=["Case differences may be intentional codes."],
                sample_size=profile.row_count,
                fingerprint=profile.fingerprint,
            )
        )
    labels = sorted(set(folded.tolist()))
    similar: list[list[str]] = []
    if 1 < len(labels) <= 30:
        for index, left in enumerate(labels):
            for right in labels[index + 1 :]:
                if left == right or _series_stem(left) == _series_stem(right):
                    continue
                if SequenceMatcher(None, left, right).ratio() >= 0.88:
                    similar.append([left, right])
                if len(similar) >= 5:
                    break
            if len(similar) >= 5:
                break
    if similar:
        findings.append(
            build_finding(
                finding_id=slug("similar-labels", name),
                category=FindingCategory.categorical,
                severity=Severity.low,
                title=f"{name} has similar labels",
                description=f"Some labels in {name} are close in spelling and may be the same category.",
                method="category_similarity",
                columns=[name],
                rows=[],
                parameters={"ratio_threshold": 0.88},
                calculated_values={"similar_pairs": similar},
                limitations=["Spelling similarity is not a recommendation to merge labels."],
                sample_size=profile.row_count,
                fingerprint=profile.fingerprint,
            )
        )
    return findings


def _series_stem(label: str) -> str:
    parts = label.split()
    if len(parts) > 1 and (len(parts[-1]) == 1 or parts[-1].isdigit()):
        return " ".join(parts[:-1])
    return label


def _rare(
    frame: pd.DataFrame,
    series: pd.Series,
    name: str,
    profile: DatasetProfile,
    settings: AnalysisSettings,
) -> list[Finding]:
    rare = rare_labels(series, settings.rare_category_threshold)
    if not rare:
        return []
    labels = [label for label, _, _ in rare]
    mask = series.notna() & series.astype(str).str.strip().isin(labels)
    return [
        build_finding(
            finding_id=slug("rare", name),
            category=FindingCategory.categorical,
            severity=Severity.low,
            title=f"{name} has rare categories",
            description=f"{len(labels)} categories in {name} are below {settings.rare_category_threshold:.0%} of non-blank values.",
            method="rare_category",
            columns=[name],
            rows=rows_where(frame, mask),
            parameters={"threshold": settings.rare_category_threshold},
            calculated_values={"rare_labels": [{"label": label, "count": count, "share": share} for label, count, share in rare]},
            limitations=["A rare category can be a valid minority, not a typo."],
            sample_size=profile.row_count,
            fingerprint=profile.fingerprint,
        )
    ]
