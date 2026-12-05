"""The analysis report. List order is the deterministic finding rank."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from csv_detective.schemas.dataset import DatasetProfile
from csv_detective.schemas.finding import Finding, SuggestedQuestion


class ComparisonSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    left_filename: str
    right_filename: str
    key: str | None = None
    key_note: str
    added_columns: list[str] = Field(default_factory=list)
    removed_columns: list[str] = Field(default_factory=list)
    added_rows: int = 0
    removed_rows: int = 0
    changed_rows: int = 0


class AnalysisReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_id: str
    created_at: str
    dataset_profile: DatasetProfile
    findings: list[Finding]
    suggested_questions: list[SuggestedQuestion]
    analysis_metadata: dict[str, Any] = Field(default_factory=dict)
    limitations: list[str] = Field(default_factory=list)
    comparison: ComparisonSummary | None = None
    provider: str = "heuristic"
