"""Pydantic models for pages, snapshots, findings, and reports."""

from web_change_agent.schemas.change import (
    CATEGORY_LABELS,
    ChangeCategory,
    ChangeDraft,
    ChangeEvidence,
    ChangeFinding,
    ChangeType,
    IgnoredChange,
    Importance,
    NumericChange,
)
from web_change_agent.schemas.comparison import ComparisonReport
from web_change_agent.schemas.page import MonitoredPage
from web_change_agent.schemas.snapshot import ContentBlock, LinkRef, NoiseRegion, PageSnapshot, SnapshotBody

__all__ = [
    "CATEGORY_LABELS",
    "ChangeCategory",
    "ChangeDraft",
    "ChangeEvidence",
    "ChangeFinding",
    "ChangeType",
    "ComparisonReport",
    "ContentBlock",
    "IgnoredChange",
    "Importance",
    "LinkRef",
    "MonitoredPage",
    "NoiseRegion",
    "NumericChange",
    "PageSnapshot",
    "SnapshotBody",
]
