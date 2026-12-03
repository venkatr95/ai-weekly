"""Run pytest and classify the process result. Status comes only from the process."""

from __future__ import annotations

from pathlib import Path

from ai_error_explainer.errors import ExecutionRefused, IsolationError
from ai_error_explainer.execution.command_runner import host_interpreter, run_argv
from ai_error_explainer.execution.sandbox_manager import docker_argv, require_docker
from ai_error_explainer.failures.pytest_parser import parse_counts
from ai_error_explainer.schemas.execution import TestExecutionResult, TestStatus
from ai_error_explainer.security import prepare_command

_OUTPUT_LIMIT = 20_000


def not_run(command: str, stage: str, note: str) -> TestExecutionResult:
    return TestExecutionResult(command=command, status=TestStatus.not_run, stage=stage, note=note)


def run_test_command(
    command: str,
    cwd: Path,
    timeout: float,
    *,
    stage: str,
    execution: str,
) -> TestExecutionResult:
    try:
        argv = prepare_command(command, host_interpreter())
    except ExecutionRefused as exc:
        return TestExecutionResult(
            command=command,
            status=TestStatus.environment_error,
            stage=stage,
            note=str(exc),
            stderr=str(exc),
        )
    if execution == "docker":
        try:
            require_docker()
        except IsolationError as exc:
            return TestExecutionResult(
                command=command,
                status=TestStatus.environment_error,
                stage=stage,
                note=str(exc),
                stderr=str(exc),
            )
        argv = docker_argv(cwd, argv)
    elif execution != "workspace":
        return not_run(command, stage, "No execution mode was selected.")
    completed = run_argv(argv, cwd, timeout)
    return classify_completed(
        command,
        stage,
        completed.exit_code,
        completed.stdout,
        completed.stderr,
        completed.duration_seconds,
        completed.timed_out,
        completed.started_at,
    )


def classify_completed(
    command: str,
    stage: str,
    exit_code: int | None,
    stdout: str,
    stderr: str,
    duration: float,
    timed_out: bool,
    started_at: str = "",
) -> TestExecutionResult:
    combined = f"{stdout}\n{stderr}"
    counts = parse_counts(combined)
    if timed_out:
        status = TestStatus.timed_out
    elif exit_code is None and "No such file" in stderr:
        status = TestStatus.environment_error
    elif "No module named pytest" in combined or "docker:" in stderr and "executable file not found" in stderr:
        status = TestStatus.environment_error
    elif exit_code == 5:
        status = TestStatus.not_run
    elif exit_code == 0:
        status = TestStatus.passed
    elif exit_code is None:
        status = TestStatus.environment_error
    else:
        status = TestStatus.failed
    note = "No other tests were collected." if exit_code == 5 else ""
    return TestExecutionResult(
        command=command,
        status=status,
        exit_code=exit_code,
        duration_seconds=round(duration, 3),
        started_at=started_at,
        stdout=_trim(stdout),
        stderr=_trim(stderr),
        tests_passed=counts["passed"] or None,
        tests_failed=(counts["failed"] + counts["errors"]) or None,
        tests_skipped=counts["skipped"] or None,
        stage=stage,
        note=note,
    )


def _trim(text: str) -> str:
    if len(text) <= _OUTPUT_LIMIT:
        return text
    return text[:_OUTPUT_LIMIT] + "\n...[truncated]"
