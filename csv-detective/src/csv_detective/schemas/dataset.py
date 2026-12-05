"""Dataset and column profiles. Row numbers are original CSV line numbers."""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ColumnType(str, Enum):
    numeric = "numeric"
    categorical = "categorical"
    boolean = "boolean"
    datetime = "datetime"
    text = "text"
    identifier = "identifier"
    unknown = "unknown"


class ColumnProfile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    inferred_type: ColumnType
    null_count: int
    null_percentage: float
    unique_count: int
    statistics: dict[str, Any] | None = None
    top_values: dict[str, int] | None = None
    warnings: list[str] = Field(default_factory=list)
    redacted: bool = False


class DatasetProfile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    filename: str
    row_count: int
    column_count: int
    memory_bytes: int
    duplicate_rows: int
    missing_cells: int
    missing_percentage: float
    columns: list[ColumnProfile]
    sample_records: list[dict[str, Any]] = Field(default_factory=list)
    encoding: str
    delimiter: str
    rejected_rows: int = 0
    rejection_reasons: dict[str, int] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)
    fingerprint: str
    rows_not_loaded: int = 0
    sampled: bool = False
    sample_size: int | None = None
    sample_seed: int | None = None
