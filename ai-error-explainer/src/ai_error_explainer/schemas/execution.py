"""Commands that actually ran, and project metadata captured with them."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, ConfigDict, Field


class TestStatus(str, Enum):
    __test__ = False

    passed = "passed"
    failed = "failed"
    timed_out = "timed_out"
    not_run = "not_run"
    environment_error = "environment_error"


class TestExecutionResult(BaseModel):
    __test__ = False

    model_config = ConfigDict(extra="forbid")

    command: str
    status: TestStatus
    exit_code: int | None = None
    duration_seconds: float = 0
    started_at: str = ""
    stdout: str = ""
    stderr: str = ""
    tests_passed: int | None = None
    tests_failed: int | None = None
    tests_skipped: int | None = None
    stage: str = "baseline"
    note: str = ""


class ProjectMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid")

    root: str
    python_files: list[str]
    test_files: list[str]
    dependency_files: list[str]
    test_framework: str | None = None
    file_count: int
    revision: str | None = None
    file_hashes: dict[str, str] = Field(default_factory=dict)
    dependencies: list[str] = Field(default_factory=list)


class EnvironmentInfo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    python_version: str
    platform: str
    pytest_version: str | None = None
    execution_mode: str
    isolation: str
    isolation_limitations: list[str] = Field(default_factory=list)
    config_identifiers: list[str] = Field(default_factory=list)
