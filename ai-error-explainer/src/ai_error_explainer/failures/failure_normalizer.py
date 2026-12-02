"""Turn parser output and a process result into Failure models."""

from __future__ import annotations

from ai_error_explainer.failures.failure_classifier import classify_failure
from ai_error_explainer.failures.traceback_parser import ParsedFailure, parse_failures
from ai_error_explainer.schemas.failure import Failure


def failures_from_output(
    text: str,
    *,
    exit_code: int | None = None,
    stdout: str | None = None,
    stderr: str | None = None,
    local_modules: set[str] | None = None,
) -> list[Failure]:
    parsed = parse_failures(text)
    if not parsed:
        parsed = [ParsedFailure(message=text.strip()[:4000], raw_output=text)]
    related = list(parsed[0].__dict__.get("related_nodeids") or [])
    failures: list[Failure] = []
    for index, item in enumerate(parsed):
        failure = Failure(
            exception_type=item.exception_type,
            message=item.message or text.strip()[:4000],
            test_name=item.test_name,
            file_path=_normalize(item.file_path),
            line_number=item.line_number,
            stack_frames=item.frames,
            stdout=stdout,
            stderr=stderr,
            exit_code=exit_code,
            raw_output=text,
            nodeid=item.nodeid,
            assertion_actual=item.assertion_actual,
            assertion_expected=item.assertion_expected,
            related_nodeids=related if index == 0 else [],
        )
        for frame in failure.stack_frames:
            frame.file_path = _normalize(frame.file_path)
        failure.category = classify_failure(failure, local_modules)
        failures.append(failure)
    return failures


def _normalize(path: str | None) -> str | None:
    if path is None:
        return None
    return path.replace("\\", "/")
