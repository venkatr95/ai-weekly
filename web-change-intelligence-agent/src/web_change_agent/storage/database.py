"""Local pages, snapshots, comparisons, and notification signatures."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from web_change_agent.errors import AgentError
from web_change_agent.schemas.comparison import ComparisonReport
from web_change_agent.schemas.page import MonitoredPage
from web_change_agent.schemas.snapshot import PageSnapshot, SnapshotBody

_SCHEMA = """
CREATE TABLE IF NOT EXISTS pages (
    page_id TEXT PRIMARY KEY,
    url TEXT NOT NULL,
    name TEXT NOT NULL,
    description TEXT,
    enabled INTEGER NOT NULL,
    status TEXT NOT NULL,
    interval_minutes INTEGER NOT NULL,
    include_selectors TEXT NOT NULL,
    exclude_selectors TEXT NOT NULL,
    render_js INTEGER NOT NULL,
    min_importance TEXT NOT NULL,
    created_at TEXT NOT NULL,
    last_checked_at TEXT,
    removed_at TEXT
);
CREATE TABLE IF NOT EXISTS snapshots (
    snapshot_id TEXT PRIMARY KEY,
    page_id TEXT NOT NULL,
    requested_url TEXT NOT NULL,
    final_url TEXT NOT NULL,
    captured_at TEXT NOT NULL,
    http_status INTEGER,
    content_hash TEXT NOT NULL,
    normalized_hash TEXT NOT NULL,
    title TEXT,
    unreliable INTEGER NOT NULL,
    unchanged INTEGER NOT NULL,
    warnings TEXT NOT NULL,
    etag TEXT,
    last_modified TEXT,
    content_type TEXT,
    duration_seconds REAL,
    extraction_mode TEXT NOT NULL,
    response_headers TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS comparisons (
    comparison_id TEXT PRIMARY KEY,
    page_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    report_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS notifications (
    signature TEXT PRIMARY KEY,
    page_id TEXT NOT NULL,
    comparison_id TEXT NOT NULL,
    notified_at TEXT NOT NULL
);
"""


class Database:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)
        (self.root / "content").mkdir(exist_ok=True)
        (self.root / "reports").mkdir(exist_ok=True)
        self.path = self.root / "monitor.sqlite"
        with self._connect() as conn:
            conn.executescript(_SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        return conn

    def save_body(self, digest: str, body: SnapshotBody) -> None:
        path = self._body_path(digest)
        if path.exists():
            return
        path.write_text(body.model_dump_json(), encoding="utf-8")

    def load_body(self, digest: str) -> SnapshotBody:
        path = self._body_path(digest)
        if not path.is_file():
            raise AgentError(f"The stored content {digest} is missing.")
        return SnapshotBody.model_validate_json(path.read_text(encoding="utf-8"))

    def _body_path(self, digest: str) -> Path:
        return self.root / "content" / f"{digest}.json"

    def insert_page(self, page: MonitoredPage) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO pages (
                    page_id, url, name, description, enabled, status, interval_minutes,
                    include_selectors, exclude_selectors, render_js, min_importance,
                    created_at, last_checked_at, removed_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                _page_row(page),
            )

    def update_page(self, page: MonitoredPage) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE pages SET
                    url=?, name=?, description=?, enabled=?, status=?, interval_minutes=?,
                    include_selectors=?, exclude_selectors=?, render_js=?, min_importance=?,
                    created_at=?, last_checked_at=?, removed_at=?
                WHERE page_id=?
                """,
                (
                    page.url,
                    page.name,
                    page.description,
                    int(page.enabled),
                    page.status,
                    page.interval_minutes,
                    json.dumps(page.include_selectors),
                    json.dumps(page.exclude_selectors),
                    int(page.render_js),
                    page.min_importance,
                    page.created_at,
                    page.last_checked_at,
                    page.removed_at,
                    page.page_id,
                ),
            )

    def list_pages(self, *, include_removed: bool = False) -> list[MonitoredPage]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM pages ORDER BY created_at, page_id").fetchall()
        pages = [_page(row) for row in rows]
        if include_removed:
            return pages
        return [page for page in pages if page.status != "removed"]

    def get_page(self, page_id: str) -> MonitoredPage | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM pages WHERE page_id = ?", (page_id,)).fetchone()
        return None if row is None else _page(row)

    def find_page(self, url: str) -> MonitoredPage | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM pages WHERE url = ? AND status != 'removed' ORDER BY created_at LIMIT 1",
                (url,),
            ).fetchone()
        return None if row is None else _page(row)

    def resolve_page(self, token: str) -> MonitoredPage:
        pages = self.list_pages(include_removed=True)
        exact = [page for page in pages if page.page_id == token or page.name.lower() == token.lower()]
        active = [page for page in exact if page.status != "removed"] or exact
        if len(active) == 1:
            return active[0]
        prefixes = [page for page in pages if page.page_id.startswith(token) and page.status != "removed"]
        if len(prefixes) == 1:
            return prefixes[0]
        known = ", ".join(page.page_id for page in pages if page.status != "removed") or "none"
        raise AgentError(f"No monitored page matches {token!r}. Known pages: {known}.")

    def insert_snapshot(self, snapshot: PageSnapshot) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO snapshots (
                    snapshot_id, page_id, requested_url, final_url, captured_at, http_status,
                    content_hash, normalized_hash, title, unreliable, unchanged, warnings,
                    etag, last_modified, content_type, duration_seconds, extraction_mode,
                    response_headers
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    snapshot.snapshot_id,
                    snapshot.page_id,
                    snapshot.requested_url,
                    snapshot.final_url,
                    snapshot.captured_at,
                    snapshot.http_status,
                    snapshot.content_hash,
                    snapshot.normalized_hash,
                    snapshot.title,
                    int(snapshot.unreliable),
                    int(snapshot.unchanged),
                    json.dumps(snapshot.extraction_warnings),
                    snapshot.etag,
                    snapshot.last_modified,
                    snapshot.content_type,
                    snapshot.duration_seconds,
                    snapshot.extraction_mode,
                    json.dumps(snapshot.response_headers),
                ),
            )

    def snapshots_for(self, page_id: str) -> list[PageSnapshot]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM snapshots WHERE page_id = ? ORDER BY rowid DESC",
                (page_id,),
            ).fetchall()
        return [self._snapshot(row) for row in rows]

    def get_snapshot(self, snapshot_id: str) -> PageSnapshot | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM snapshots WHERE snapshot_id = ?", (snapshot_id,)).fetchone()
        return None if row is None else self._snapshot(row)

    def save_comparison(self, report: ComparisonReport) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO comparisons (comparison_id, page_id, created_at, report_json) VALUES (?, ?, ?, ?)",
                (report.comparison_id, report.page_id, report.generated_at, report.model_dump_json()),
            )

    def get_comparison(self, comparison_id: str) -> ComparisonReport | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT report_json FROM comparisons WHERE comparison_id = ?",
                (comparison_id,),
            ).fetchone()
        if row is None:
            return None
        return ComparisonReport.model_validate_json(row["report_json"])

    def latest_comparison(self) -> ComparisonReport | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT report_json FROM comparisons ORDER BY created_at DESC, comparison_id DESC LIMIT 1"
            ).fetchone()
        if row is None:
            return None
        return ComparisonReport.model_validate_json(row["report_json"])

    def has_signature(self, signature: str) -> bool:
        with self._connect() as conn:
            row = conn.execute("SELECT 1 FROM notifications WHERE signature = ?", (signature,)).fetchone()
        return row is not None

    def save_signature(self, signature: str, page_id: str, comparison_id: str, notified_at: str) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO notifications (signature, page_id, comparison_id, notified_at)
                VALUES (?, ?, ?, ?)
                """,
                (signature, page_id, comparison_id, notified_at),
            )

    def _snapshot(self, row: sqlite3.Row) -> PageSnapshot:
        body = self.load_body(row["content_hash"])
        return PageSnapshot(
            snapshot_id=row["snapshot_id"],
            page_id=row["page_id"],
            requested_url=row["requested_url"],
            final_url=row["final_url"],
            captured_at=row["captured_at"],
            http_status=row["http_status"],
            content_hash=row["content_hash"],
            normalized_hash=row["normalized_hash"],
            title=row["title"] or body.title,
            normalized_text=body.normalized_text,
            content_blocks=body.blocks,
            headings=body.headings,
            noise=body.noise,
            extraction_warnings=json.loads(row["warnings"]),
            unreliable=bool(row["unreliable"]) or body.unreliable,
            unchanged=bool(row["unchanged"]),
            extraction_mode=row["extraction_mode"],
            content_type=row["content_type"],
            etag=row["etag"],
            last_modified=row["last_modified"],
            duration_seconds=row["duration_seconds"],
            normalization=body.normalization,
            response_headers=json.loads(row["response_headers"]),
        )


def _page(row: sqlite3.Row) -> MonitoredPage:
    return MonitoredPage(
        page_id=row["page_id"],
        url=row["url"],
        name=row["name"],
        description=row["description"],
        enabled=bool(row["enabled"]),
        status=row["status"],
        interval_minutes=row["interval_minutes"],
        include_selectors=json.loads(row["include_selectors"]),
        exclude_selectors=json.loads(row["exclude_selectors"]),
        render_js=bool(row["render_js"]),
        min_importance=row["min_importance"],
        created_at=row["created_at"],
        last_checked_at=row["last_checked_at"],
        removed_at=row["removed_at"],
    )


def _page_row(page: MonitoredPage) -> tuple:
    return (
        page.page_id,
        page.url,
        page.name,
        page.description,
        int(page.enabled),
        page.status,
        page.interval_minutes,
        json.dumps(page.include_selectors),
        json.dumps(page.exclude_selectors),
        int(page.render_js),
        page.min_importance,
        page.created_at,
        page.last_checked_at,
        page.removed_at,
    )
