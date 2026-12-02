"""Pydantic records shared by the pipeline."""

from ai_error_explainer.schemas.diagnosis import CauseStatus, CodeEvidence, Diagnosis
from ai_error_explainer.schemas.execution import EnvironmentInfo, ProjectMetadata, TestExecutionResult, TestStatus
from ai_error_explainer.schemas.failure import Failure, FailureCategory, StackFrame
from ai_error_explainer.schemas.patch import ProposedPatch
from ai_error_explainer.schemas.report import DiagnosisReport

__all__ = [
    "CauseStatus",
    "CodeEvidence",
    "Diagnosis",
    "DiagnosisReport",
    "EnvironmentInfo",
    "Failure",
    "FailureCategory",
    "ProjectMetadata",
    "ProposedPatch",
    "StackFrame",
    "TestExecutionResult",
    "TestStatus",
]
