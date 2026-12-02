"""SQLite index plus one directory of artifacts per session."""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from ai_error_explainer.errors import ExplainerError
from ai_error_explainer.schemas.report import DiagnosisReport
from ai_error_explainer.storage.artifact_store import write_artifacts

_ID = re.compile(r"^[A-Za-z0-9._-]+$")


class SessionData(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_id: str
    project_path: str
    test_command: str | None = None
    timeout: float = 30
    execution: str = "none"
    provider: str = "heuristic"
    model: str | None = None
    max_files: int = 200
    patch_applied: bool = False
    workspace: str | None = None
    nodeid: str | None = None
    report: DiagnosisReport


class SessionStore:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)
        self._db_path = self.root / "sessions.sqlite"
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                    id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    project_path TEXT NOT NULL,
                    patch_status TEXT NOT NULL,
                    workspace_path TEXT,
                    report_json TEXT NOT NULL
                )
                """
            )

    def save(self, data: SessionData) -> Path:
        directory = self.root / data.session_id
        directory.mkdir(parents=True, exist_ok=True)
        payload = data.model_dump_json(indent=2)
        (directory / "session.json").write_text(payload, encoding="utf-8")
        write_artifacts(directory, data.report, data.report.failure.raw_output or data.report.failure.message)
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO sessions (id, created_at, project_path, patch_status, workspace_path, report_json)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    created_at=excluded.created_at,
                    project_path=excluded.project_path,
                    patch_status=excluded.patch_status,
                    workspace_path=excluded.workspace_path,
                    report_json=excluded.report_json
                """,
                (
                    data.session_id,
                    data.report.created_at,
                    data.project_path,
                    data.report.patch_status,
                    data.workspace,
                    data.report.model_dump_json(),
                ),
            )
        (self.root / "latest.txt").write_text(data.session_id, encoding="utf-8")
        return directory

    def load(self, session_id: str) -> SessionData:
        directory = self._directory(session_id)
        return SessionData.model_validate_json((directory / "session.json").read_text(encoding="utf-8"))

    def directory(self, session_id: str) -> Path:
        return self._directory(session_id)

    def _directory(self, session_id: str) -> Path:
        resolved = session_id
        if session_id == "latest":
            pointer = self.root / "latest.txt"
            if not pointer.is_file():
                raise ExplainerError("There is no session yet.")
            resolved = pointer.read_text(encoding="utf-8").strip()
        if not _ID.fullmatch(resolved):
            raise ExplainerError(f"Invalid session id {session_id!r}.")
        directory = self.root / resolved
        if not (directory / "session.json").is_file():
            raise ExplainerError(f"Unknown session {resolved}.")
        return directory

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self._db_path)
        connection.row_factory = sqlite3.Row
        return connection
