"""Proposed patch records."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class ProposedPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: str
    unified_diff: str
    affected_files: list[str]
    rationale: str
    risks: list[str] = Field(default_factory=list)
    applied: bool = False
    patch_hash: str = ""
    applies_cleanly: bool = False
