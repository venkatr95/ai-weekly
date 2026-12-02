"""Parsed failure records."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, ConfigDict, Field


class FailureCategory(str, Enum):
    assertion = "assertion"
    runtime = "runtime"
    import_error = "import"
    dependency = "dependency"
    configuration = "configuration"
    data = "data"
    async_issue = "async"
    environment = "environment"
    unknown = "unknown"


class StackFrame(BaseModel):
    model_config = ConfigDict(extra="forbid")

    file_path: str | None = None
    line_number: int | None = None
    function: str | None = None
    code: str | None = None


class Failure(BaseModel):
    model_config = ConfigDict(extra="forbid")

    exception_type: str | None = None
    message: str
    test_name: str | None = None
    file_path: str | None = None
    line_number: int | None = None
    stack_frames: list[StackFrame] = Field(default_factory=list)
    stdout: str | None = None
    stderr: str | None = None
    exit_code: int | None = None
    category: FailureCategory = FailureCategory.unknown
    raw_output: str = ""
    nodeid: str | None = None
    assertion_actual: str | None = None
    assertion_expected: str | None = None
    related_nodeids: list[str] = Field(default_factory=list)
