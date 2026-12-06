"""Register a page, store a snapshot, and compare two snapshots."""

from __future__ import annotations

import re
import uuid
from datetime import datetime, timezone
from pathlib import Path

from web_change_agent.ai.provider import Transport, apply_explanations
from web_change_agent.comparison.diff import compare_blocks
from web_change_agent.config import Settings, settings_from_env
from web_change_agent.errors import AgentError, RetrievalError, UrlGuardError
from web_change_agent.extraction.browser import render_html
from web_change_agent.extraction.extractor import extract_html
from web_change_agent.monitoring.rules import is_due, meets_importance
from web_change_agent.normalization.text import sha256_bytes, sha256_text
from web_change_agent.notifications.dedup import finding_signature
from web_change_agent.reporting.render import render_json, render_markdown
from web_change_agent.retrieval.http_client import Retrieval, Retriever
from web_change_agent.schemas.comparison import ComparisonReport
from web_change_agent.schemas.page import MonitoredPage
from web_change_agent.schemas.snapshot import PageSnapshot, SnapshotBody
from web_change_agent.security.url_guard import validate_url
from web_change_agent.semantic.interpret import build_findings
from web_change_agent.semantic.validate import evidence_problems
from web_change_agent.storage.database import Database

SHRINK_MIN_CHARS = 400
SHRINK_RATIO = 0.2
BASE_LIMITATIONS = [
    "Importance is an informational ranking, not a legal, financial, or compliance determination.",
    "Differences were observed between two successful snapshots. The later retrieval time is not the time the page changed.",
    "This tool does not provide legal, regulatory, or purchasing advice and does not act on a change.",
    "A public page can be fetched only within the site's access rules. Authentication and access controls are not bypassed.",
]


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def new_id(prefix: str) -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return f"{prefix}-{stamp}-{uuid.uuid4().hex[:8]}"


def slugify(name: str) -> str:
    value = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return (value or "page")[:48]


class Monitor:
    def __init__(self, root: Path, settings: Settings, retriever: Retriever | None = None) -> None:
        self.settings = settings
        self.db = Database(root)
        self.retriever = retriever or Retriever(settings)

    def add_page(
        self,
        *,
        url: str,
        name: str,
        description: str | None = None,
        interval_minutes: int = 0,
        include_selectors: list[str] | None = None,
        exclude_selectors: list[str] | None = None,
        render_js: bool = False,
        min_importance: str = "informational",
    ) -> tuple[MonitoredPage, PageSnapshot]:
        validate_url(url, resolver=self.retriever.resolver, allow_private=self.settings.allow_private)
        if self.db.find_page(url) is not None:
            raise AgentError(f"{url} is already monitored. Use snapshot or check to capture it again.")
        page = MonitoredPage(
            page_id=self._unique_id(slugify(name)),
            url=url,
            name=name,
            description=description,
            interval_minutes=interval_minutes,
            include_selectors=list(include_selectors or []),
            exclude_selectors=list(exclude_selectors or []),
            render_js=render_js,
            min_importance=min_importance,
            created_at=utc_now(),
        )
        self.db.insert_page(page)
        snapshot = self.capture(page)
        return page, snapshot

    def capture(self, page: MonitoredPage, *, when: str | None = None) -> PageSnapshot:
        when = when or utc_now()
        try:
            retrieval, mode = self._retrieve(page)
        except (RetrievalError, UrlGuardError, AgentError) as exc:
            snapshot = self._store_failure(page, str(exc), when)
            page.last_checked_at = when
            self.db.update_page(page)
            return snapshot
        previous = self._latest(page.page_id)
        if retrieval.not_modified and previous is not None:
            snapshot = self._store_unchanged(page, previous, retrieval, when)
        else:
            snapshot = self._store_retrieval(page, retrieval, mode, when, previous)
        page.last_checked_at = when
        self.db.update_page(page)
        return snapshot

    def check(
        self,
        *,
        page: MonitoredPage | None = None,
        all_pages: bool = False,
        force: bool = False,
        transport: Transport | None = None,
    ) -> list[str]:
        if page is None and not all_pages:
            raise AgentError("Choose a page or pass --all.")
        pages = [page] if page is not None else [item for item in self.db.list_pages() if item.enabled]
        if page is not None and not page.enabled and not force:
            raise AgentError(f"{page.page_id} is paused. Resume it or pass --force.")
        messages: list[str] = []
        now = datetime.now(timezone.utc).replace(microsecond=0)
        for item in pages:
            if not force and not is_due(item.last_checked_at, item.interval_minutes, now):
                messages.append(
                    f"Skipped {item.page_id}. The interval is {item.interval_minutes} minutes. Pass --force to check now."
                )
                continue
            before = self._latest(item.page_id)
            snapshot = self.capture(item)
            if snapshot.unreliable and (before is None or snapshot.snapshot_id != before.snapshot_id):
                messages.append(
                    f"{item.page_id}: retrieval or extraction is unreliable. No content removal was reported. "
                    + "; ".join(snapshot.extraction_warnings)
                )
                continue
            if before is None or snapshot.unchanged or snapshot.content_hash == before.content_hash:
                messages.append(f"{item.page_id}: no content change since the previous snapshot.")
                continue
            report = self.compare_stored(item, before, snapshot, transport=transport)
            notified = self._notify(item, report)
            self.db.save_comparison(report)
            self._write_report(report)
            if notified:
                messages.append(
                    f"{item.page_id}: {len(report.substantive_changes)} substantive change(s); notified {', '.join(notified)}."
                )
            elif report.substantive_changes:
                messages.append(
                    f"{item.page_id}: {len(report.substantive_changes)} substantive change(s). "
                    "No new notification was sent."
                )
            else:
                messages.append(f"{item.page_id}: snapshots differ only by ignored or low-value changes.")
        return messages

    def compare_stored(
        self,
        page: MonitoredPage,
        previous: PageSnapshot,
        current: PageSnapshot,
        *,
        transport: Transport | None = None,
        generated_at: str | None = None,
    ) -> ComparisonReport:
        return compare_snapshots(
            previous,
            current,
            page_id=page.page_id,
            page_name=page.name,
            url=page.url,
            settings=self.settings,
            transport=transport,
            generated_at=generated_at,
        )

    def resolve_snapshot(self, page_id: str, token: str | None, *, newest: bool) -> PageSnapshot:
        snapshots = self.db.snapshots_for(page_id)
        if not snapshots:
            raise AgentError(f"{page_id} has no snapshots.")
        if token is None:
            return snapshots[0] if newest else snapshots[0]
        matches = [item for item in snapshots if item.snapshot_id == token or item.snapshot_id.startswith(token)]
        if len(matches) == 1:
            return matches[0]
        dated = [item for item in snapshots if item.captured_at[:10] == token]
        if dated:
            return dated[0]
        available = ", ".join(sorted({item.captured_at[:10] for item in snapshots})) or "none"
        raise AgentError(
            f"No snapshot for {page_id} matches {token}. Available dates: {available}. "
            "The comparison gap is reported instead of assuming a change."
        )

    def _retrieve(self, page: MonitoredPage) -> tuple[Retrieval, str]:
        previous = self._latest(page.page_id)
        conditional = None
        if previous is not None and (previous.etag or previous.last_modified):
            conditional = (previous.etag, previous.last_modified)
        if page.render_js:
            warnings = self.retriever.ensure_allowed(page.url)
            html = render_html(
                page.url,
                wait_selector=page.include_selectors[0] if page.include_selectors else None,
                allow_private=self.settings.allow_private,
                guard=lambda target: validate_url(
                    target,
                    resolver=self.retriever.resolver,
                    allow_private=self.settings.allow_private,
                ),
            )
            return (
                Retrieval(
                    requested_url=page.url,
                    final_url=page.url,
                    status=None,
                    headers={},
                    body=html.encode("utf-8"),
                    duration_seconds=0.0,
                    warnings=[
                        *warnings,
                        "The body was rendered in a browser. The HTTP status was not taken from the static client.",
                    ],
                    content_type="text/html",
                ),
                "browser",
            )
        retrieval = self.retriever.fetch(page.url, conditional=conditional)
        return retrieval, "static"

    def _store_retrieval(
        self,
        page: MonitoredPage,
        retrieval: Retrieval,
        mode: str,
        when: str,
        previous: PageSnapshot | None,
    ) -> PageSnapshot:
        raw = retrieval.body.decode("utf-8", errors="replace")
        extracted = extract_html(
            raw,
            include_selectors=page.include_selectors,
            exclude_selectors=page.exclude_selectors,
            mode=mode,
        )
        warnings = list(extracted.warnings) + list(retrieval.warnings)
        unreliable = extracted.unreliable
        if retrieval.status is not None and retrieval.status >= 400:
            unreliable = True
            warnings.append(
                f"The site returned HTTP {retrieval.status}. "
                "This is a retrieval result, not a finding that the page content was removed."
            )
            if retrieval.status in {401, 403}:
                warnings.append("The tool does not bypass authentication or access controls.")
        if retrieval.content_type and "html" not in retrieval.content_type.lower() and not retrieval.content_type.lower().startswith("text/"):
            unreliable = True
            warnings.append(f"Unexpected content type: {retrieval.content_type}.")
        if previous is not None and previous.title and extracted.title and previous.title != extracted.title:
            warnings.append(f"The page title changed from {previous.title!r} to {extracted.title!r}.")
        extracted.warnings = warnings
        extracted.unreliable = unreliable
        return self._persist(page, retrieval, extracted, when, unchanged=False)

    def _store_unchanged(
        self,
        page: MonitoredPage,
        previous: PageSnapshot,
        retrieval: Retrieval,
        when: str,
    ) -> PageSnapshot:
        body = self.db.load_body(previous.content_hash)
        snapshot = previous.model_copy(
            update={
                "snapshot_id": new_id("snapshot"),
                "captured_at": when,
                "http_status": retrieval.status,
                "final_url": retrieval.final_url,
                "unchanged": True,
                "duration_seconds": retrieval.duration_seconds,
                "etag": retrieval.etag or previous.etag,
                "last_modified": retrieval.last_modified or previous.last_modified,
                "response_headers": retrieval.headers,
                "extraction_warnings": list(previous.extraction_warnings),
            }
        )
        self.db.save_body(snapshot.content_hash, body)
        self.db.insert_snapshot(snapshot)
        return snapshot

    def _store_failure(self, page: MonitoredPage, message: str, when: str) -> PageSnapshot:
        extracted = SnapshotBody(
            raw_html="",
            warnings=[message],
            unreliable=True,
            extraction_mode="static",
            normalization={"failed": True},
        )
        retrieval = Retrieval(
            requested_url=page.url,
            final_url=page.url,
            status=None,
            headers={},
            body=b"",
            duration_seconds=0.0,
            warnings=[message],
        )
        return self._persist(page, retrieval, extracted, when, unchanged=False)

    def _persist(
        self,
        page: MonitoredPage,
        retrieval: Retrieval,
        extracted: SnapshotBody,
        when: str,
        *,
        unchanged: bool,
    ) -> PageSnapshot:
        raw_bytes = extracted.raw_html.encode("utf-8")
        content_hash = sha256_bytes(raw_bytes)
        self.db.save_body(content_hash, extracted)
        snapshot = PageSnapshot(
            snapshot_id=new_id("snapshot"),
            page_id=page.page_id,
            requested_url=retrieval.requested_url,
            final_url=retrieval.final_url,
            captured_at=when,
            http_status=retrieval.status,
            content_hash=content_hash,
            normalized_hash=sha256_text(extracted.normalized_text),
            title=extracted.title,
            normalized_text=extracted.normalized_text,
            content_blocks=extracted.blocks,
            headings=extracted.headings,
            noise=extracted.noise,
            extraction_warnings=list(extracted.warnings),
            unreliable=extracted.unreliable,
            unchanged=unchanged,
            extraction_mode=extracted.extraction_mode,
            content_type=retrieval.content_type,
            etag=retrieval.etag,
            last_modified=retrieval.last_modified,
            duration_seconds=retrieval.duration_seconds,
            normalization=extracted.normalization,
            response_headers=retrieval.headers,
        )
        self.db.insert_snapshot(snapshot)
        return snapshot

    def _latest(self, page_id: str) -> PageSnapshot | None:
        snapshots = self.db.snapshots_for(page_id)
        return snapshots[0] if snapshots else None

    def _unique_id(self, base: str) -> str:
        candidate = base
        suffix = 2
        while self.db.get_page(candidate) is not None:
            candidate = f"{base}-{suffix}"
            suffix += 1
        return candidate

    def _notify(self, page: MonitoredPage, report: ComparisonReport) -> list[str]:
        sent: list[str] = []
        for finding in report.substantive_changes:
            if not meets_importance(finding.importance.value, page.min_importance):
                continue
            signature = finding_signature(page.page_id, finding)
            if self.db.has_signature(signature):
                continue
            self.db.save_signature(signature, page.page_id, report.comparison_id, report.generated_at)
            sent.append(finding.finding_id)
        report.notified_finding_ids = sent
        return sent

    def _write_report(self, report: ComparisonReport) -> None:
        destination = self.db.root / "reports" / report.comparison_id
        destination.with_suffix(".md").write_text(render_markdown(report), encoding="utf-8")
        destination.with_suffix(".json").write_text(render_json(report), encoding="utf-8")


def compare_snapshots(
    previous: PageSnapshot,
    current: PageSnapshot,
    *,
    page_id: str,
    page_name: str,
    url: str,
    settings: Settings | None = None,
    transport: Transport | None = None,
    generated_at: str | None = None,
    comparison_id: str | None = None,
) -> ComparisonReport:
    settings = settings or settings_from_env()
    warnings = list(dict.fromkeys([*previous.extraction_warnings, *current.extraction_warnings]))
    limitations = list(BASE_LIMITATIONS)
    unreliable = previous.unreliable or current.unreliable
    if (
        len(previous.normalized_text) >= SHRINK_MIN_CHARS
        and len(current.normalized_text) < SHRINK_RATIO * len(previous.normalized_text)
    ):
        unreliable = True
        warnings.append(
            f"Extracted text shrank from {len(previous.normalized_text)} to {len(current.normalized_text)} characters. "
            "The missing text was not reported as a removal."
        )
    if previous.title and current.title and previous.title != current.title:
        warning = f"The page title changed from {previous.title!r} to {current.title!r}."
        if warning not in warnings:
            warnings.append(warning)
    drafts: list = []
    ignored = []
    unchanged: dict[str, list[str]] = {}
    if previous.snapshot_id == current.snapshot_id:
        limitations.append("Both sides of this comparison are the same snapshot.")
    elif unreliable:
        limitations.append(
            "Extraction or retrieval quality was too low to report additions, removals, or modifications."
        )
    else:
        drafts, ignored, unchanged = compare_blocks(
            previous.content_blocks,
            current.content_blocks,
            previous.noise,
            current.noise,
        )
    findings = build_findings(
        drafts,
        previous_snapshot_id=previous.snapshot_id,
        current_snapshot_id=current.snapshot_id,
        unchanged_lines=unchanged,
    )
    kept = []
    for finding in findings:
        problems = evidence_problems(finding, previous.normalized_text, current.normalized_text)
        if problems:
            warnings.extend(f"{finding.finding_id}: {problem}" for problem in problems)
            continue
        kept.append(finding)
    kept, notes = apply_explanations(settings, page_name, kept, transport)
    limitations.extend(notes)
    if previous.http_status and previous.http_status >= 400 or (current.http_status and current.http_status >= 400):
        status = "http_error"
    elif unreliable:
        status = "unreliable"
    else:
        status = "ok"
    return ComparisonReport(
        comparison_id=comparison_id or new_id("comparison"),
        page_id=page_id,
        page_name=page_name,
        url=url,
        previous_snapshot_id=previous.snapshot_id,
        current_snapshot_id=current.snapshot_id,
        previous_captured_at=previous.captured_at,
        current_captured_at=current.captured_at,
        observation=(
            f"Observed between {previous.captured_at} and {current.captured_at}. "
            "This does not mean the change occurred at the later retrieval time."
        ),
        retrieval_status=status,
        substantive_changes=kept,
        ignored_changes=ignored,
        extraction_warnings=warnings,
        limitations=limitations,
        generated_at=generated_at or utc_now(),
        provider=settings.resolved_provider(),
        unreliable=unreliable,
        previous_http_status=previous.http_status,
        current_http_status=current.http_status,
    )


def compare_html(
    previous_html: str,
    current_html: str,
    *,
    page_name: str = "Page",
    url: str = "https://example.com/page",
    previous_at: str = "2026-11-28T00:00:00+00:00",
    current_at: str = "2026-12-05T00:00:00+00:00",
    settings: Settings | None = None,
    transport: Transport | None = None,
    include_selectors: list[str] | None = None,
    exclude_selectors: list[str] | None = None,
    generated_at: str | None = None,
) -> ComparisonReport:
    """Compare two HTML documents without fetching either one."""

    settings = settings or Settings(no_llm=True)
    previous = _offline_snapshot("previous", previous_html, previous_at, include_selectors, exclude_selectors)
    current = _offline_snapshot("current", current_html, current_at, include_selectors, exclude_selectors)
    return compare_snapshots(
        previous,
        current,
        page_id="offline",
        page_name=page_name,
        url=url,
        settings=settings,
        transport=transport,
        generated_at=generated_at,
        comparison_id="comparison-offline",
    )


def _offline_snapshot(
    label: str,
    html: str,
    captured_at: str,
    include_selectors: list[str] | None,
    exclude_selectors: list[str] | None,
) -> PageSnapshot:
    extracted = extract_html(html, include_selectors=include_selectors, exclude_selectors=exclude_selectors)
    digest = sha256_bytes(html.encode("utf-8"))
    return PageSnapshot(
        snapshot_id=f"snapshot-{label}-{digest[:12]}",
        page_id="offline",
        requested_url="https://example.com/offline",
        final_url="https://example.com/offline",
        captured_at=captured_at,
        http_status=200,
        content_hash=digest,
        normalized_hash=sha256_text(extracted.normalized_text),
        title=extracted.title,
        normalized_text=extracted.normalized_text,
        content_blocks=extracted.blocks,
        headings=extracted.headings,
        noise=extracted.noise,
        extraction_warnings=list(extracted.warnings),
        unreliable=extracted.unreliable,
        extraction_mode=extracted.extraction_mode,
        content_type="text/html",
        normalization=extracted.normalization,
    )
