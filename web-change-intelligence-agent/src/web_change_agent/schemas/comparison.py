"""A comparison between two stored snapshots."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from web_change_agent.schemas.change import ChangeFinding, IgnoredChange


class ComparisonReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    comparison_id: str
    page_id: str
    page_name: str
    url: str
    previous_snapshot_id: str
    current_snapshot_id: str
    previous_captured_at: str
    current_captured_at: str
    observation: str
    retrieval_status: str
    substantive_changes: list[ChangeFinding] = Field(default_factory=list)
    ignored_changes: list[IgnoredChange] = Field(default_factory=list)
    extraction_warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    generated_at: str
    provider: str
    unreliable: bool = False
    previous_http_status: int | None = None
    current_http_status: int | None = None
    notified_finding_ids: list[str] = Field(default_factory=list)
