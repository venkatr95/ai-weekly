"""A page the user asked the tool to watch."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class MonitoredPage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    page_id: str
    url: str
    name: str
    description: str | None = None
    enabled: bool = True
    status: str = "active"
    interval_minutes: int = 0
    include_selectors: list[str] = Field(default_factory=list)
    exclude_selectors: list[str] = Field(default_factory=list)
    render_js: bool = False
    min_importance: str = "informational"
    created_at: str
    last_checked_at: str | None = None
    removed_at: str | None = None
