"""One retrieval of a page. Historical rows are never overwritten."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class LinkRef(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str
    href: str
    normalized_href: str


class ContentBlock(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: str
    section: str
    text: str
    raw_text: str
    location: str
    links: list[LinkRef] = Field(default_factory=list)


class NoiseRegion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: str
    text: str
    raw_html_hash: str


class SnapshotBody(BaseModel):
    """Normalized content stored once per hash."""

    model_config = ConfigDict(extra="forbid")

    raw_html: str
    title: str | None = None
    headings: list[str] = Field(default_factory=list)
    blocks: list[ContentBlock] = Field(default_factory=list)
    noise: list[NoiseRegion] = Field(default_factory=list)
    normalized_text: str = ""
    warnings: list[str] = Field(default_factory=list)
    unreliable: bool = False
    normalization: dict[str, object] = Field(default_factory=dict)
    extraction_mode: str = "static"


class PageSnapshot(BaseModel):
    model_config = ConfigDict(extra="forbid")

    snapshot_id: str
    page_id: str
    requested_url: str
    final_url: str
    captured_at: str
    http_status: int | None = None
    content_hash: str
    normalized_hash: str
    title: str | None = None
    normalized_text: str = ""
    content_blocks: list[ContentBlock] = Field(default_factory=list)
    headings: list[str] = Field(default_factory=list)
    noise: list[NoiseRegion] = Field(default_factory=list)
    extraction_warnings: list[str] = Field(default_factory=list)
    unreliable: bool = False
    unchanged: bool = False
    extraction_mode: str = "static"
    content_type: str | None = None
    etag: str | None = None
    last_modified: str | None = None
    duration_seconds: float | None = None
    normalization: dict[str, object] = Field(default_factory=dict)
    response_headers: dict[str, str] = Field(default_factory=dict)
