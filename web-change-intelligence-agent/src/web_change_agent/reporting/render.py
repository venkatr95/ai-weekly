"""Render a comparison. Numbers in the report come from the finding records."""

from __future__ import annotations

from web_change_agent.comparison.numbers import format_percent
from web_change_agent.schemas.change import CATEGORY_LABELS, ChangeCategory, ChangeFinding
from web_change_agent.schemas.comparison import ComparisonReport


def render_json(report: ComparisonReport) -> str:
    return report.model_dump_json(indent=2)


def render_markdown(report: ComparisonReport) -> str:
    lines = [
        f"# {report.page_name}",
        "",
        f"- URL: {report.url}",
        f"- Page ID: {report.page_id}",
        f"- Previous snapshot: {report.previous_snapshot_id} ({report.previous_captured_at})",
        f"- Current snapshot: {report.current_snapshot_id} ({report.current_captured_at})",
        f"- Observation: {report.observation}",
        f"- Retrieval status: {report.retrieval_status}",
        f"- Provider: {report.provider}",
        "",
        "## Retrieval",
        "",
        f"- Previous HTTP status: {report.previous_http_status if report.previous_http_status is not None else 'not recorded'}",
        f"- Current HTTP status: {report.current_http_status if report.current_http_status is not None else 'not recorded'}",
        "",
        f"## Substantive changes detected: {len(report.substantive_changes)}",
        "",
    ]
    if not report.substantive_changes:
        lines.append("No substantive content change was reported.")
        lines.append("")
    for index, finding in enumerate(report.substantive_changes, start=1):
        lines.extend(_finding_lines(index, finding))
    lines.append("## Ignored changes")
    lines.append("")
    if not report.ignored_changes:
        lines.append("None.")
    else:
        for item in report.ignored_changes:
            lines.append(f"- {item.detail} ({item.reason})")
    lines.append("")
    lines.append("## Extraction warnings")
    lines.append("")
    if report.extraction_warnings:
        lines.extend(f"- {warning}" for warning in report.extraction_warnings)
    else:
        lines.append("None.")
    lines.append("")
    lines.append("## Uncertainties and limitations")
    lines.append("")
    lines.extend(f"- {item}" for item in report.limitations)
    if report.notified_finding_ids:
        lines.extend(["", "## Notifications", ""])
        lines.append(
            "These findings met the page importance threshold and had not been notified before: "
            + ", ".join(report.notified_finding_ids)
            + "."
        )
    lines.append("")
    return "\n".join(lines)


def _finding_lines(index: int, finding: ChangeFinding) -> list[str]:
    labels = ", ".join(CATEGORY_LABELS[ChangeCategory(category)] for category in finding.categories)
    lines = [
        f"### Change {index}: {finding.summary}",
        "",
        f"**{finding.importance.value.capitalize()} importance**",
        "",
        f"- Section: {finding.section or 'Page'}",
        f"- Change type: {finding.change_type.value}",
        f"- Category: {labels}",
        f"- Confidence: {finding.confidence}",
    ]
    if finding.evidence:
        first = finding.evidence[0]
        if first.previous_text:
            lines.append(f"- Previous value: {first.previous_text}")
        else:
            lines.append("- Previous value: not present in the previous snapshot")
        if first.current_text:
            lines.append(f"- Current value: {first.current_text}")
        else:
            lines.append("- Current value: not present in the current snapshot")
    if finding.numeric_changes:
        change = finding.numeric_changes[0]
        if change.percent_change is not None and change.direction in {"increase", "decrease"}:
            lines.append(f"- Change: {format_percent(abs(change.percent_change))} {change.direction}")
        else:
            lines.append(f"- Change: {change.calculation}")
        lines.append(f"- Calculation: {change.calculation}")
    lines.extend(["", "Explanation:", "", finding.explanation, ""])
    if finding.potential_impact:
        lines.extend([f"Possible impact: {finding.potential_impact}", ""])
    if finding.limitations:
        lines.append("Limitations:")
        lines.append("")
        lines.extend(f"- {item}" for item in finding.limitations)
        lines.append("")
    lines.append("Evidence:")
    lines.append("")
    for item in finding.evidence:
        lines.append(f"- Section: {item.section}")
        lines.append(f"  - Previous snapshot: {item.previous_snapshot_id}")
        lines.append(f"  - Current snapshot: {item.current_snapshot_id}")
        if item.previous_location:
            lines.append(f"  - Previous location: {item.previous_location}")
        if item.current_location:
            lines.append(f"  - Current location: {item.current_location}")
        if item.previous_text:
            lines.append(f"  - Previous text: {item.previous_text}")
        if item.current_text:
            lines.append(f"  - Current text: {item.current_text}")
    for change in finding.numeric_changes:
        lines.append(
            f"- Calculated values: {change.previous_raw} -> {change.current_raw} ({change.calculation})"
        )
    lines.append("")
    return lines
