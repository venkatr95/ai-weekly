"""Deterministic change records. Numeric fields are calculated, not generated."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, ConfigDict, Field


class ChangeCategory(str, Enum):
    pricing = "pricing"
    product_features = "product_features"
    documentation = "documentation"
    api = "api"
    legal = "legal"
    privacy = "privacy"
    security = "security"
    availability = "availability"
    policy = "policy"
    content = "content"
    technical = "technical"
    cosmetic = "cosmetic"


CATEGORY_LABELS = {
    ChangeCategory.pricing: "Pricing",
    ChangeCategory.product_features: "Product features",
    ChangeCategory.documentation: "Documentation",
    ChangeCategory.api: "API",
    ChangeCategory.legal: "Legal",
    ChangeCategory.privacy: "Privacy",
    ChangeCategory.security: "Security",
    ChangeCategory.availability: "Availability",
    ChangeCategory.policy: "Policy",
    ChangeCategory.content: "Content",
    ChangeCategory.technical: "Technical",
    ChangeCategory.cosmetic: "Cosmetic",
}

CATEGORY_PRIORITY = (
    ChangeCategory.security,
    ChangeCategory.legal,
    ChangeCategory.privacy,
    ChangeCategory.pricing,
    ChangeCategory.api,
    ChangeCategory.availability,
    ChangeCategory.product_features,
    ChangeCategory.policy,
    ChangeCategory.technical,
    ChangeCategory.documentation,
    ChangeCategory.content,
    ChangeCategory.cosmetic,
)


class Importance(str, Enum):
    critical = "critical"
    high = "high"
    medium = "medium"
    low = "low"
    informational = "informational"


IMPORTANCE_RANK = {
    Importance.critical: 5,
    Importance.high: 4,
    Importance.medium: 3,
    Importance.low: 2,
    Importance.informational: 1,
}


class ChangeType(str, Enum):
    added = "added"
    removed = "removed"
    modified = "modified"


class NumericChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    previous_raw: str
    current_raw: str
    previous_value: float | None = None
    current_value: float | None = None
    unit: str
    direction: str
    absolute_change: float | None = None
    percent_change: float | None = None
    calculation: str


class ChangeEvidence(BaseModel):
    model_config = ConfigDict(extra="forbid")

    previous_snapshot_id: str
    current_snapshot_id: str
    section: str | None = None
    previous_text: str | None = None
    current_text: str | None = None
    previous_location: str | None = None
    current_location: str | None = None


class IgnoredChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str
    detail: str
    section: str | None = None
    previous_text: str | None = None
    current_text: str | None = None


class ChangeDraft(BaseModel):
    """One aligned block change before grouping and explanation."""

    model_config = ConfigDict(extra="forbid")

    sequence: int
    change_type: ChangeType
    section: str
    previous_text: str | None = None
    current_text: str | None = None
    previous_location: str | None = None
    current_location: str | None = None
    categories: list[ChangeCategory]
    importance: Importance
    numeric_changes: list[NumericChange] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    confidence: str = "medium"


class ChangeFinding(BaseModel):
    model_config = ConfigDict(extra="forbid")

    finding_id: str
    categories: list[ChangeCategory]
    category: str
    importance: Importance
    change_type: ChangeType
    summary: str
    explanation: str
    evidence: list[ChangeEvidence]
    potential_impact: str | None = None
    confidence: str
    limitations: list[str] = Field(default_factory=list)
    numeric_changes: list[NumericChange] = Field(default_factory=list)
    section: str | None = None
