"""Evidence and root-cause records."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, ConfigDict, Field


class CauseStatus(str, Enum):
    confirmed = "confirmed"
    likely = "likely"
    possible = "possible"
    unknown = "unknown"


class CodeEvidence(BaseModel):
    model_config = ConfigDict(extra="forbid")

    evidence_id: str
    file_path: str
    start_line: int
    end_line: int
    excerpt: str
    explanation: str


class Diagnosis(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: str
    root_cause: str
    status: CauseStatus
    confidence: str
    evidence: list[CodeEvidence] = Field(default_factory=list)
    alternative_hypotheses: list[str] = Field(default_factory=list)
    affected_files: list[str] = Field(default_factory=list)
    unresolved_questions: list[str] = Field(default_factory=list)
    execution_path: str = ""
    facts: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
