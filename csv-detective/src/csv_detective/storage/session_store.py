"""SQLite index of analysis sessions. Delete removes the index row and the JSON file."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from csv_detective.errors import DetectiveError
from csv_detective.schemas.report import AnalysisReport
from csv_detective.storage.artifact_store import write_artifact


class SessionStore:
    def __init__(self, directory: Path) -> None:
        self.directory = directory
        self.directory.mkdir(parents=True, exist_ok=True)
        self.database = self.directory / "sessions.sqlite"
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                    id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    source_path TEXT NOT NULL,
                    report_path TEXT NOT NULL
                )
                """
            )

    def save(self, report: AnalysisReport, source: str) -> None:
        path = write_artifact(self.directory, report)
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO sessions (id, created_at, source_path, report_path)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    created_at=excluded.created_at,
                    source_path=excluded.source_path,
                    report_path=excluded.report_path
                """,
                (report.session_id, report.created_at, source, str(path)),
            )

    def load(self, session_id: str) -> AnalysisReport:
        chosen = self.latest_id() if session_id == "latest" else session_id
        if chosen is None:
            raise DetectiveError("No analysis session is stored.")
        with self._connect() as connection:
            row = connection.execute("SELECT report_path FROM sessions WHERE id = ?", (chosen,)).fetchone()
        if row is None:
            raise DetectiveError(f"No session named {chosen}.")
        return AnalysisReport.model_validate_json(Path(row[0]).read_text(encoding="utf-8"))

    def discard(self, session_id: str) -> str:
        chosen = self.latest_id() if session_id == "latest" else session_id
        if chosen is None:
            raise DetectiveError("No analysis session is stored.")
        with self._connect() as connection:
            row = connection.execute("SELECT report_path FROM sessions WHERE id = ?", (chosen,)).fetchone()
            if row is None:
                raise DetectiveError(f"No session named {chosen}.")
            connection.execute("DELETE FROM sessions WHERE id = ?", (chosen,))
        path = Path(row[0])
        if path.is_file():
            path.unlink()
        return chosen

    def latest_id(self) -> str | None:
        with self._connect() as connection:
            row = connection.execute("SELECT id FROM sessions ORDER BY created_at DESC LIMIT 1").fetchone()
        return None if row is None else str(row[0])

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.database)
