"""A finding cites a method, thresholds, values, and original CSV rows."""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class FindingCategory(str, Enum):
    quality = "quality"
    outlier = "outlier"
    distribution = "distribution"
    categorical = "categorical"
    trend = "trend"
    relationship = "relationship"
    comparison = "comparison"
    overview = "overview"


class Severity(str, Enum):
    critical = "critical"
    high = "high"
    medium = "medium"
    low = "low"
    informational = "informational"


class Finding(BaseModel):
    model_config = ConfigDict(extra="forbid")

    finding_id: str
    category: FindingCategory
    severity: Severity
    title: str
    description: str
    affected_columns: list[str] = Field(default_factory=list)
    affected_rows: list[int] = Field(default_factory=list)
    method: str
    parameters: dict[str, Any] = Field(default_factory=dict)
    calculated_values: dict[str, Any] = Field(default_factory=dict)
    explanation: str | None = None
    limitations: list[str] = Field(default_factory=list)
    sample_size: int = 0
    missing_treatment: str = "Rows with a missing value in a required column were left out of that calculation."
    dataset_fingerprint: str = ""
    rank: int = 0


class SuggestedQuestion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str
    rationale: str
    related_findings: list[str] = Field(default_factory=list)
    required_columns: list[str] = Field(default_factory=list)
    analysis_method: str
