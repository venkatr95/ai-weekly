"""Full-row copies and repeated identifiers or business keys."""

from __future__ import annotations

from csv_detective.config import AnalysisSettings
from csv_detective.findings.evidence_collector import rows_where, slug
from csv_detective.findings.finding_builder import build_finding
from csv_detective.ingestion.csv_loader import LoadedTable, user_columns
from csv_detective.schemas.dataset import ColumnType, DatasetProfile
from csv_detective.schemas.finding import Finding, FindingCategory, Severity


def duplicate_findings(loaded: LoadedTable, profile: DatasetProfile, settings: AnalysisSettings) -> list[Finding]:
    frame = loaded.frame
    columns = user_columns(frame)
    findings: list[Finding] = []
    if not columns or frame.empty:
        return findings
    data = frame[columns]
    copies = data.duplicated(keep=False)
    if bool(copies.any()):
        rows = rows_where(frame, copies)
        findings.append(
            build_finding(
                finding_id="duplicate-rows",
                category=FindingCategory.quality,
                severity=Severity.medium,
                title="Some rows are exact copies",
                description=f"{profile.duplicate_rows} extra rows repeat an earlier row exactly.",
                method="exact_row_duplicate",
                columns=columns,
                rows=rows,
                parameters={"keep": "first is the original, later copies are extras"},
                calculated_values={"extra_duplicate_rows": profile.duplicate_rows, "rows_in_duplicate_groups": len(rows)},
                limitations=["Exact copies can be legitimate repeated events when no business key is configured."],
                sample_size=profile.row_count,
                fingerprint=profile.fingerprint,
            )
        )
    keys = []
    if settings.key_column and settings.key_column in columns:
        keys.append(settings.key_column)
    else:
        keys.extend(column.name for column in profile.columns if column.inferred_type == ColumnType.identifier)
    for name in keys:
        repeated = data[name].duplicated(keep=False) & data[name].notna()
        if not bool(repeated.any()):
            continue
        rows = rows_where(frame, repeated)
        configured = settings.key_column == name
        findings.append(
            build_finding(
                finding_id=slug("duplicate-key", name),
                category=FindingCategory.quality,
                severity=Severity.high if configured else Severity.medium,
                title=f"{name} is repeated",
                description=f"{len(rows)} rows share a repeated value in {name}.",
                method="duplicate_identifier" if not configured else "duplicate_business_key",
                columns=[name],
                rows=rows,
                parameters={"configured_key": configured},
                calculated_values={"repeated_row_count": len(rows), "unique_repeated_values": int(data.loc[repeated, name].nunique())},
                limitations=["A repeated identifier is a data-quality signal. It is not proof that the rows are the same event."],
                sample_size=profile.row_count,
                fingerprint=profile.fingerprint,
            )
        )
    return findings
