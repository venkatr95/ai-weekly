"""The diagnosis report. Verified is true only when a targeted test actually passed."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ai_error_explainer.schemas.diagnosis import CauseStatus, Diagnosis
from ai_error_explainer.schemas.execution import EnvironmentInfo, ProjectMetadata, TestExecutionResult, TestStatus
from ai_error_explainer.schemas.failure import Failure
from ai_error_explainer.schemas.patch import ProposedPatch


def execution_supports_verification(
    baseline: list[TestExecutionResult],
    verification: list[TestExecutionResult],
) -> bool:
    """True when a targeted command ran, exited 0, and no regression command failed."""

    del baseline
    targeted = [item for item in verification if item.stage == "targeted"]
    if not targeted:
        return False
    for item in targeted:
        if item.status != TestStatus.passed or item.exit_code != 0:
            return False
    for item in verification:
        if item.stage == "regression" and item.status == TestStatus.failed:
            return False
    return True


class DiagnosisReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_id: str
    project_path: str
    created_at: str
    failure: Failure
    diagnosis: Diagnosis
    proposed_patch: ProposedPatch | None = None
    baseline_results: list[TestExecutionResult] = Field(default_factory=list)
    verification_results: list[TestExecutionResult] = Field(default_factory=list)
    verification_scope: str = "none"
    limitations: list[str] = Field(default_factory=list)
    project: ProjectMetadata | None = None
    environment: EnvironmentInfo | None = None
    patch_status: str = "not_proposed"
    verified: bool = False
    commands: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def check_claims(self) -> "DiagnosisReport":
        supported = execution_supports_verification(self.baseline_results, self.verification_results)
        if self.verified and not supported:
            raise ValueError("verified requires a targeted test that exited 0.")
        if self.diagnosis.status == CauseStatus.confirmed and not supported:
            raise ValueError("confirmed requires a targeted test that exited 0.")
        return self
