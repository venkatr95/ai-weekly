"""Reports and schemas refuse unverified success claims."""

import pytest
from pydantic import ValidationError

from ai_error_explainer.execution.resource_limits import SUITE_LIMIT, TARGETED_LIMIT
from ai_error_explainer.reporting.markdown_report import render_markdown
from ai_error_explainer.schemas.diagnosis import CauseStatus, Diagnosis
from ai_error_explainer.schemas.execution import ProjectMetadata, TestExecutionResult, TestStatus
from ai_error_explainer.schemas.failure import Failure, FailureCategory
from ai_error_explainer.schemas.report import DiagnosisReport


def _diagnosis(status: CauseStatus) -> Diagnosis:
    return Diagnosis(
        summary="The function returns the discount amount.",
        root_cause="It multiplies and divides, and the test expects the remainder.",
        status=status,
        confidence=status.value,
    )


def _result(status: TestStatus, exit_code: int | None, stage: str) -> TestExecutionResult:
    return TestExecutionResult(
        command="pytest tests/test_discount.py::test_calculate_discount -q",
        status=status,
        exit_code=exit_code,
        stage=stage,
        stdout="passed" if status == TestStatus.passed else "failed",
    )


def _report(status: CauseStatus, verified: bool, results: list[TestExecutionResult]) -> DiagnosisReport:
    return DiagnosisReport(
        session_id="session-1",
        project_path="examples/discount_bug",
        created_at="2026-11-29T00:00:00+00:00",
        failure=Failure(
            message="assert 20.0 == 80",
            exception_type="AssertionError",
            category=FailureCategory.assertion,
        ),
        diagnosis=_diagnosis(status),
        baseline_results=[_result(TestStatus.failed, 1, "baseline")],
        verification_results=results,
        verified=verified,
    )


def test_schema_rejects_confirmed_without_a_passing_targeted_test() -> None:
    with pytest.raises(ValidationError):
        _report(CauseStatus.confirmed, False, [])
    with pytest.raises(ValidationError):
        _report(CauseStatus.likely, True, [_result(TestStatus.failed, 1, "targeted")])


def test_schema_accepts_confirmed_when_targeted_passed_and_regression_did_not_fail() -> None:
    report = _report(
        CauseStatus.confirmed,
        True,
        [
            _result(TestStatus.passed, 0, "targeted"),
            _result(TestStatus.not_run, 5, "regression"),
        ],
    )
    assert report.verified


def test_schema_rejects_confirmed_when_a_regression_failed() -> None:
    with pytest.raises(ValidationError):
        _report(
            CauseStatus.confirmed,
            False,
            [
                _result(TestStatus.passed, 0, "targeted"),
                _result(TestStatus.failed, 1, "regression"),
            ],
        )


def test_markdown_prints_passed_only_for_exit_zero() -> None:
    quiet = _report(CauseStatus.likely, False, [_result(TestStatus.not_run, None, "targeted")])
    quiet.limitations = [TARGETED_LIMIT, SUITE_LIMIT]
    text = render_markdown(quiet)
    assert "PASSED " not in text
    assert "Verification: not verified." in text
    assert "This is not a probability." in text
    assert TARGETED_LIMIT in text
    assert SUITE_LIMIT in text

    ran = _report(CauseStatus.confirmed, True, [_result(TestStatus.passed, 0, "targeted")])
    rendered = render_markdown(ran)
    assert "PASSED pytest tests/test_discount.py::test_calculate_discount -q" in rendered
    assert "Verification: the targeted test passed" in rendered


def test_markdown_records_start_time_and_dependency_requirements() -> None:
    report = _report(CauseStatus.likely, False, [])
    report.baseline_results[0].started_at = "2026-12-03T01:02:03+00:00"
    report.project = ProjectMetadata(
        root="examples/discount_bug",
        python_files=["discount.py"],
        test_files=["tests/test_discount.py"],
        dependency_files=["requirements.txt"],
        file_count=2,
        dependencies=["pytest==8.4.0", "typer>=0.12"],
    )
    rendered = render_markdown(report)
    assert "Started: 2026-12-03T01:02:03+00:00" in rendered
    assert "Dependencies: pytest==8.4.0, typer>=0.12" in rendered


def test_a_failed_result_with_the_word_passed_in_output_is_not_labeled_passed() -> None:
    result = TestExecutionResult(
        command="pytest tests/test_discount.py -q",
        status=TestStatus.failed,
        exit_code=1,
        stage="baseline",
        stdout="1 passed, 1 failed",
    )
    report = _report(CauseStatus.likely, False, [result])
    rendered = render_markdown(report)
    assert "PASSED pytest" not in rendered
    assert "1 passed, 1 failed" in rendered
