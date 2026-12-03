"""Markdown report. PASSED is printed only for a command that exited 0."""

from __future__ import annotations

from ai_error_explainer.schemas.execution import TestExecutionResult, TestStatus
from ai_error_explainer.schemas.report import DiagnosisReport


def render_markdown(report: DiagnosisReport) -> str:
    lines: list[str] = [
        "# Diagnosis report",
        "",
        f"Session: `{report.session_id}`",
        f"Project: `{report.project_path}`",
        f"Generated: {report.created_at}",
        "",
        "## Failure summary",
        "",
        report.diagnosis.summary,
        "",
        f"Classification: `{report.failure.category.value}`",
        f"Exception: `{report.failure.exception_type or 'unknown'}`",
    ]
    if report.failure.nodeid:
        lines.append(f"Test: `{report.failure.nodeid}`")
    if report.failure.related_nodeids:
        lines.append("Related failures: " + ", ".join(f"`{item}`" for item in report.failure.related_nodeids))
    lines.extend(["", "## Relevant traceback frames", ""])
    if report.failure.stack_frames:
        for frame in report.failure.stack_frames:
            location = frame.file_path or "unknown"
            if frame.line_number:
                location = f"{location}:{frame.line_number}"
            function = f" in {frame.function}" if frame.function else ""
            lines.append(f"- `{location}`{function}")
            if frame.code:
                lines.append(f"  `{frame.code}`")
    else:
        lines.append("No stack frames were parsed.")
    lines.extend(
        [
            "",
            "## Root cause",
            "",
            f"Status: `{report.diagnosis.status.value}`",
            f"Confidence label: {report.diagnosis.confidence}. This is not a probability.",
            "",
            report.diagnosis.root_cause,
            "",
            "Execution path:",
            "",
            report.diagnosis.execution_path or "Not traced.",
        ]
    )
    if report.diagnosis.facts:
        lines.extend(["", "Facts:", ""])
        lines.extend(f"- {fact}" for fact in report.diagnosis.facts)
    if report.diagnosis.assumptions:
        lines.extend(["", "Assumptions:", ""])
        lines.extend(f"- {item}" for item in report.diagnosis.assumptions)
    lines.extend(["", "## Evidence", ""])
    if report.diagnosis.evidence:
        for item in report.diagnosis.evidence:
            lines.append(f"### {item.evidence_id} `{item.file_path}:{item.start_line}-{item.end_line}`")
            lines.append("")
            lines.append(item.explanation)
            lines.append("")
            lines.append("```python")
            lines.append(item.excerpt)
            lines.append("```")
            lines.append("")
    else:
        lines.append("No source excerpt was grounded in a project file.")
        lines.append("")
    lines.extend(["## Proposed patch", ""])
    patch = report.proposed_patch
    if patch is None:
        lines.append("No patch was proposed.")
    else:
        lines.append(patch.summary)
        lines.append("")
        lines.append("```diff")
        lines.append(patch.unified_diff.rstrip())
        lines.append("```")
        lines.append("")
        lines.append("## Why this patch")
        lines.append("")
        lines.append(patch.rationale)
        if patch.risks:
            lines.extend(["", "Patch risks:", ""])
            lines.extend(f"- {risk}" for risk in patch.risks)
    if report.diagnosis.alternative_hypotheses:
        lines.extend(["", "## Other hypotheses", ""])
        lines.extend(f"- {item}" for item in report.diagnosis.alternative_hypotheses)
    lines.extend(["", "## Patch application", ""])
    lines.append(f"Patch status: `{report.patch_status}`.")
    if report.verified:
        lines.append("Verification: the targeted test passed after the patch was applied in the isolated workspace.")
    else:
        lines.append("Verification: not verified.")
    lines.extend(["", "## Test commands", ""])
    if report.commands:
        lines.extend(f"- `{command}`" for command in report.commands)
    else:
        lines.append("No test command was run.")
    lines.extend(["", "## Test results", "", f"Verification scope: `{report.verification_scope}`.", ""])
    lines.extend(_stage("Baseline", report.baseline_results))
    lines.extend(_stage("After the patch", report.verification_results))
    lines.extend(["", "## Remaining risks", ""])
    risks = list(report.limitations)
    if patch is not None:
        risks.extend(patch.risks)
    if risks:
        lines.extend(f"- {item}" for item in _unique(risks))
    else:
        lines.append("None recorded.")
    lines.extend(["", "## Unresolved questions", ""])
    if report.diagnosis.unresolved_questions:
        lines.extend(f"- {item}" for item in report.diagnosis.unresolved_questions)
    else:
        lines.append("None recorded.")
    lines.extend(["", "## Reproducibility", ""])
    env = report.environment
    if env is not None:
        lines.append(f"- Python {env.python_version}")
        lines.append(f"- Platform: {env.platform}")
        lines.append(f"- pytest: {env.pytest_version or 'not imported'}")
        lines.append(f"- Execution mode: {env.execution_mode}")
        lines.append(f"- Isolation: {env.isolation}")
        for item in env.config_identifiers:
            lines.append(f"- {item}")
        for note in env.isolation_limitations:
            lines.append(f"- {note}")
    if report.project is not None:
        lines.append(f"- Project revision: {report.project.revision or 'not a git root'}")
        lines.append(f"- Indexed Python files: {len(report.project.python_files)}")
        if report.project.dependencies:
            lines.append(f"- Dependencies: {', '.join(report.project.dependencies)}")
        else:
            lines.append("- Dependencies: none declared")
        if patch is not None and patch.patch_hash:
            lines.append(f"- Patch sha256: `{patch.patch_hash}`")
    lines.append("")
    return "\n".join(lines)


def _stage(title: str, results: list[TestExecutionResult]) -> list[str]:
    lines = [f"### {title}", ""]
    if not results:
        lines.append("Not recorded.")
        lines.append("")
        return lines
    for result in results:
        lines.append(f"#### {result.stage}")
        lines.append("")
        lines.append(f"Command: `{result.command}`")
        lines.append(f"Status: `{result.status.value}`")
        if result.exit_code is None:
            lines.append("Exit code: not recorded")
        else:
            lines.append(f"Exit code: {result.exit_code}")
        lines.append(f"Duration: {result.duration_seconds}s")
        if result.started_at:
            lines.append(f"Started: {result.started_at}")
        if result.tests_passed is not None or result.tests_failed is not None:
            lines.append(
                "Counts: "
                f"passed={result.tests_passed if result.tests_passed is not None else 'unknown'}, "
                f"failed={result.tests_failed if result.tests_failed is not None else 'unknown'}, "
                f"skipped={result.tests_skipped if result.tests_skipped is not None else 'unknown'}"
            )
        if result.note:
            lines.append(result.note)
        if result.status == TestStatus.passed and result.exit_code == 0:
            lines.append(f"PASSED {result.command}")
        if result.stdout.strip():
            lines.extend(["", "```text", _clip(result.stdout), "```"])
        if result.stderr.strip():
            lines.extend(["", "stderr:", "", "```text", _clip(result.stderr), "```"])
        lines.append("")
    return lines


def _clip(text: str, limit: int = 80) -> str:
    rows = text.splitlines()
    if len(rows) <= limit:
        return text.rstrip()
    head = rows[:40]
    tail = rows[-20:]
    return "\n".join(head + ["...[truncated]..."] + tail)


def _unique(items: list[str]) -> list[str]:
    seen: set[str] = set()
    ordered: list[str] = []
    for item in items:
        if item in seen:
            continue
        seen.add(item)
        ordered.append(item)
    return ordered
