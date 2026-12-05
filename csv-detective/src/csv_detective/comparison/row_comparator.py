"""Row comparison. Without a key, identical contents are not treated as a stable identity."""

from __future__ import annotations

from collections import Counter

import pandas as pd

from csv_detective.config import LINE, AnalysisSettings
from csv_detective.comparison.distribution_comparator import distribution_changes
from csv_detective.comparison.schema_comparator import schema_changes
from csv_detective.findings.evidence_collector import slug
from csv_detective.findings.finding_builder import build_finding
from csv_detective.ingestion.csv_loader import LoadedTable, load_csv, user_columns
from csv_detective.profiling.dataset_profiler import profile_dataset
from csv_detective.schemas.dataset import DatasetProfile
from csv_detective.schemas.finding import Finding, FindingCategory, Severity
from csv_detective.schemas.report import ComparisonSummary


def compare_tables(
    left_path,
    right_path,
    settings: AnalysisSettings,
) -> tuple[LoadedTable, DatasetProfile, list[Finding], ComparisonSummary, DatasetProfile]:
    left = load_csv(left_path, settings)
    right = load_csv(right_path, settings)
    left_profile = profile_dataset(left, settings)
    right_profile = profile_dataset(right, settings)
    schema = schema_changes(left_profile, right_profile)
    findings: list[Finding] = []
    if schema["added_columns"] or schema["removed_columns"] or schema["type_changes"]:
        findings.append(
            build_finding(
                finding_id="schema-change",
                category=FindingCategory.comparison,
                severity=Severity.high if schema["removed_columns"] or schema["added_columns"] else Severity.medium,
                title="The columns are not the same",
                description="At least one column was added, removed, or inferred as a different type.",
                method="schema_compare",
                columns=schema["added_columns"] + schema["removed_columns"],
                rows=[],
                parameters={},
                calculated_values=schema,
                limitations=["Type changes can come from the values present in each file, not only from a renamed field."],
                sample_size=left_profile.row_count + right_profile.row_count,
                fingerprint=left_profile.fingerprint,
            )
        )
    shifts = distribution_changes(left_profile, right_profile)
    if shifts:
        findings.append(
            build_finding(
                finding_id="distribution-change",
                category=FindingCategory.comparison,
                severity=Severity.medium,
                title="Some column summaries changed",
                description=f"{len(shifts)} column summaries moved past the comparison thresholds.",
                method="distribution_compare",
                columns=sorted({item["column"] for item in shifts}),
                rows=[],
                parameters={"missing_rate_change": 0.1, "median_relative_change": 0.2, "category_total_variation": 0.3},
                calculated_values={"changes": shifts},
                limitations=["A summary change is not a row-level edit."],
                sample_size=left_profile.row_count + right_profile.row_count,
                fingerprint=left_profile.fingerprint,
            )
        )
    added_rows, removed_rows, changed_rows, key_note, row_finding = _rows(left, right, left_profile, settings)
    if row_finding is not None:
        findings.append(row_finding)
    summary = ComparisonSummary(
        left_filename=left.filename,
        right_filename=right.filename,
        key=settings.key_column,
        key_note=key_note,
        added_columns=schema["added_columns"],
        removed_columns=schema["removed_columns"],
        added_rows=added_rows,
        removed_rows=removed_rows,
        changed_rows=changed_rows,
    )
    return left, left_profile, findings, summary, right_profile


def _rows(
    left: LoadedTable,
    right: LoadedTable,
    profile: DatasetProfile,
    settings: AnalysisSettings,
) -> tuple[int, int, int, str, Finding | None]:
    left_columns = user_columns(left.frame)
    right_columns = user_columns(right.frame)
    shared = [name for name in left_columns if name in right_columns]
    key = settings.key_column
    if key and key in shared:
        return _keyed(left, right, shared, key, profile)
    note = "No matching key was configured, so exact row identity cannot be established. The counts below compare row contents only."
    if not shared:
        return 0, 0, 0, note, None
    left_counts = Counter(_signature(left.frame, shared))
    right_counts = Counter(_signature(right.frame, shared))
    added = sum((right_counts - left_counts).values())
    removed = sum((left_counts - right_counts).values())
    finding = build_finding(
        finding_id="row-multiset",
        category=FindingCategory.comparison,
        severity=Severity.informational,
        title="Row contents differ, without a stable key",
        description=f"{added} content rows are only in the second file and {removed} are only in the first.",
        method="content_multiset",
        columns=shared,
        rows=[],
        parameters={"key": None},
        calculated_values={"added_content_rows": added, "removed_content_rows": removed},
        limitations=[note],
        sample_size=profile.row_count,
        fingerprint=profile.fingerprint,
    )
    return added, removed, 0, note, finding


def _keyed(
    left: LoadedTable,
    right: LoadedTable,
    shared: list[str],
    key: str,
    profile: DatasetProfile,
) -> tuple[int, int, int, str, Finding]:
    value_columns = [name for name in shared if name != key]
    left_rows = _by_key(left.frame, key, value_columns)
    right_rows = _by_key(right.frame, key, value_columns)
    added = sorted(set(right_rows) - set(left_rows))
    removed = sorted(set(left_rows) - set(right_rows))
    changed = []
    for item in sorted(set(left_rows) & set(right_rows)):
        if left_rows[item]["values"] != right_rows[item]["values"]:
            changed.append(str(item))
    note = f"Rows were matched on {key}."
    finding = build_finding(
        finding_id=slug("row-key", key),
        category=FindingCategory.comparison,
        severity=Severity.medium if changed or added or removed else Severity.informational,
        title=f"Rows matched on {key}",
        description=f"{len(added)} keys were added, {len(removed)} were removed, and {len(changed)} keys have different values.",
        method="key_match",
        columns=[key],
        rows=[],
        parameters={"key": key},
        calculated_values={
            "added_keys": added[:20],
            "removed_keys": removed[:20],
            "changed_keys": changed[:20],
            "added_count": len(added),
            "removed_count": len(removed),
            "changed_count": len(changed),
        },
        limitations=["Only the configured key is used. Duplicate keys keep the last row in each file."],
        sample_size=profile.row_count,
        fingerprint=profile.fingerprint,
    )
    return len(added), len(removed), len(changed), note, finding


def _signature(frame: pd.DataFrame, columns: list[str]) -> list[tuple[str, ...]]:
    signatures = []
    for _, row in frame[columns].iterrows():
        signatures.append(tuple("" if pd.isna(row[column]) else str(row[column]) for column in columns))
    return signatures


def _by_key(frame: pd.DataFrame, key: str, columns: list[str]) -> dict[str, dict]:
    indexed: dict[str, dict] = {}
    for _, row in frame.iterrows():
        if pd.isna(row[key]):
            continue
        indexed[str(row[key])] = {
            "line": int(row[LINE]),
            "values": tuple("" if pd.isna(row[column]) else str(row[column]) for column in columns),
        }
    return indexed
