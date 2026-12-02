"""Run the targeted test and, when requested, its neighbors."""

from __future__ import annotations

from pathlib import Path

from ai_error_explainer.execution.test_runner import not_run, run_test_command
from ai_error_explainer.schemas.execution import TestExecutionResult
from ai_error_explainer.verification.regression_analyzer import full_command, regression_command, targeted_command


def verify(
    workspace: Path,
    *,
    execution: str,
    timeout: float,
    nodeid: str | None,
    fallback_command: str | None,
    scope: str,
    patch_applied: bool,
) -> list[TestExecutionResult]:
    if not patch_applied:
        command = targeted_command(nodeid, fallback_command) or "pytest"
        return [not_run(command, "targeted", "The patch has not been applied.")]
    if execution not in {"workspace", "docker"}:
        command = targeted_command(nodeid, fallback_command) or "pytest"
        return [not_run(command, "targeted", "No execution mode was selected.")]
    command = targeted_command(nodeid, fallback_command)
    results: list[TestExecutionResult] = []
    if command is None:
        results.append(not_run("pytest", "targeted", "The failing test was not identified."))
    else:
        results.append(run_test_command(command, workspace, timeout, stage="targeted", execution=execution))
    if scope in {"regression", "full"}:
        related = regression_command(nodeid)
        if related is None:
            results.append(not_run("pytest", "regression", "The failing test file was not identified."))
        else:
            results.append(run_test_command(related, workspace, timeout, stage="regression", execution=execution))
    if scope == "full":
        results.append(run_test_command(full_command(), workspace, timeout, stage="full", execution=execution))
    return results
