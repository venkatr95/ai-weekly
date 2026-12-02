"""Promote a diagnosis only when the recorded commands support it."""

from __future__ import annotations

from ai_error_explainer.schemas.diagnosis import CauseStatus
from ai_error_explainer.schemas.execution import TestExecutionResult, TestStatus


def promote_status(
    pre_status: CauseStatus,
    family: str | None,
    verification: list[TestExecutionResult],
    alternatives: list[str],
) -> CauseStatus:
    targeted = next((item for item in verification if item.stage == "targeted"), None)
    regression = [item for item in verification if item.stage == "regression"]
    if targeted is None or targeted.status == TestStatus.not_run:
        if pre_status == CauseStatus.confirmed:
            return CauseStatus.likely
        return pre_status
    passed = targeted.status == TestStatus.passed and targeted.exit_code == 0
    if not passed:
        if pre_status == CauseStatus.unknown:
            return CauseStatus.unknown
        return CauseStatus.possible
    if any(item.status == TestStatus.failed for item in regression):
        return CauseStatus.possible
    if alternatives:
        return CauseStatus.possible
    regression_passed = any(item.status == TestStatus.passed for item in regression)
    if family == "constant_fit" and not regression_passed:
        return CauseStatus.likely
    return CauseStatus.confirmed


def verification_scope(results: list[TestExecutionResult]) -> str:
    stages = {item.stage for item in results if item.status != TestStatus.not_run}
    if "full" in stages:
        return "full"
    if "regression" in stages:
        return "regression"
    if "targeted" in stages:
        return "targeted"
    return "none"
