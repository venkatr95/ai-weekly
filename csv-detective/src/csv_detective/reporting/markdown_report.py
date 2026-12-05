"""A readable report. Every number in a finding is also in its calculated values or description."""

from __future__ import annotations

from csv_detective.schemas.finding import FindingCategory
from csv_detective.schemas.report import AnalysisReport

_SECTIONS = (
    (FindingCategory.quality, "Data-quality findings"),
    (FindingCategory.outlier, "Outlier analysis"),
    (FindingCategory.distribution, "Distributions"),
    (FindingCategory.categorical, "Categorical analysis"),
    (FindingCategory.trend, "Trends"),
    (FindingCategory.relationship, "Relationships"),
    (FindingCategory.comparison, "Comparison"),
    (FindingCategory.overview, "Overview notes"),
)


def render_markdown(report: AnalysisReport) -> str:
    profile = report.dataset_profile
    lines = [
        f"# CSV Detective: {profile.filename}",
        "",
        f"Generated: {report.created_at}",
        f"Session: `{report.session_id}`",
        "",
        "## Executive summary",
        "",
    ]
    if report.findings:
        for finding in report.findings[:5]:
            lines.append(f"- {finding.severity.value}: {finding.title}")
    else:
        lines.append("No findings were produced from the configured checks.")
    lines.extend(["", "## Dataset overview", ""])
    lines.append(f"- Rows loaded: {profile.row_count}")
    lines.append(f"- Columns: {profile.column_count}")
    lines.append(f"- Memory: {profile.memory_bytes} bytes")
    lines.append(f"- Duplicate extra rows: {profile.duplicate_rows}")
    lines.append(f"- Missing cells: {profile.missing_cells} ({profile.missing_percentage:.2%})")
    lines.append(f"- Encoding: {profile.encoding}")
    lines.append(f"- Delimiter: `{profile.delimiter}`")
    lines.append(f"- Rejected rows: {profile.rejected_rows}")
    lines.append(f"- Rows not loaded: {profile.rows_not_loaded}")
    lines.append(f"- Fingerprint: `{profile.fingerprint}`")
    if profile.sampled:
        lines.append(f"- Statistical sample: {profile.sample_size} rows, seed {profile.sample_seed}")
    lines.extend(["", "| Column | Type | Missing | Unique |", "|---|---|---|---|"])
    for column in profile.columns:
        lines.append(
            f"| {column.name} | {column.inferred_type.value} | {column.null_count} | {column.unique_count} |"
        )
    if profile.warnings:
        lines.extend(["", "Parsing warnings:"])
        lines.extend(f"- {warning}" for warning in profile.warnings)
    if profile.sample_records:
        lines.extend(["", "Sample records (sensitive columns are redacted):", ""])
        for record in profile.sample_records:
            rendered = ", ".join(f"{key}={value}" for key, value in record.items())
            lines.append(f"- {rendered}")
    for category, title in _SECTIONS:
        selected = [finding for finding in report.findings if finding.category == category]
        if not selected and category in {FindingCategory.comparison, FindingCategory.overview, FindingCategory.distribution}:
            continue
        lines.extend(["", f"## {title}", ""])
        if not selected:
            lines.append("None.")
            continue
        for finding in selected:
            lines.extend(_finding_block(finding))
    lines.extend(["", "## Suggested questions", ""])
    if report.suggested_questions:
        for question in report.suggested_questions:
            lines.append(f"- {question.question}")
            lines.append(f"  - Why: {question.rationale}")
            lines.append(f"  - Method: {question.analysis_method}")
            if question.related_findings:
                lines.append(f"  - Findings: {', '.join(question.related_findings)}")
    else:
        lines.append("None.")
    lines.extend(["", "## Calculation details", ""])
    for finding in report.findings:
        lines.append(f"### {finding.finding_id}")
        lines.append("")
        lines.append(f"- Method: `{finding.method}`")
        lines.append(f"- Rank: {finding.rank}")
        lines.append(f"- Sample size: {finding.sample_size}")
        lines.append(f"- Missing data: {finding.missing_treatment}")
        lines.append(f"- Parameters: `{finding.parameters}`")
        lines.append(f"- Calculated values: `{finding.calculated_values}`")
        if finding.affected_rows:
            shown = ", ".join(str(row) for row in finding.affected_rows[:30])
            lines.append(f"- Rows: {shown}")
        lines.append("")
    lines.extend(["## Limitations", ""])
    for item in report.limitations:
        lines.append(f"- {item}")
    if report.comparison is not None:
        lines.extend(["", "## Comparison scope", ""])
        lines.append(report.comparison.key_note)
        lines.append(
            f"Added rows: {report.comparison.added_rows}. Removed rows: {report.comparison.removed_rows}. Changed rows: {report.comparison.changed_rows}."
        )
    lines.append("")
    return "\n".join(lines)


def _finding_block(finding) -> list[str]:
    lines = [
        f"### {finding.title}",
        "",
        finding.explanation or finding.description,
        "",
        f"- Severity: `{finding.severity.value}`",
        f"- Method: `{finding.method}`",
        f"- Columns: {', '.join(finding.affected_columns) or 'none'}",
    ]
    if finding.affected_rows:
        lines.append(f"- Rows: {', '.join(str(row) for row in finding.affected_rows[:20])}")
    for note in finding.limitations:
        lines.append(f"- Caveat: {note}")
    lines.append("")
    return lines
