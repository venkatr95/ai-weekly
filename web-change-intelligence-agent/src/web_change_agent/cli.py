"""Command line for registering pages and comparing snapshots."""

from __future__ import annotations

import logging
from pathlib import Path

import typer

from web_change_agent.config import Settings, load_dotenv, settings_from_env
from web_change_agent.errors import AgentError
from web_change_agent.evaluation import evaluate_manifest, format_evaluation
from web_change_agent.pipeline import Monitor, compare_html, utc_now
from web_change_agent.reporting.render import render_json, render_markdown
from web_change_agent.retrieval.http_client import Retriever

app = typer.Typer(add_completion=False, no_args_is_help=True)
_PROJECT = Path(__file__).resolve().parents[2]


def main(argv: list[str] | None = None) -> int:
    load_dotenv(_PROJECT / ".env")
    try:
        app(args=argv, standalone_mode=False)
    except AgentError as exc:
        typer.echo(str(exc), err=True)
        return 2
    except typer.Exit as exc:
        return int(exc.exit_code or 0)
    return 0


def build_retriever(settings: Settings) -> Retriever:
    return Retriever(settings)


def _settings(no_llm: bool, allow_private: bool) -> Settings:
    settings = settings_from_env()
    settings.no_llm = no_llm or settings.no_llm
    settings.allow_private = allow_private
    return settings


def _monitor(data_dir: Path, no_llm: bool, allow_private: bool) -> Monitor:
    settings = _settings(no_llm, allow_private)
    return Monitor(data_dir, settings, build_retriever(settings))


def _configure_logging(verbose: bool) -> None:
    logging.basicConfig(level=logging.DEBUG if verbose else logging.INFO, format="%(levelname)s %(message)s")


@app.command()
def add(
    url: str = typer.Option(..., "--url"),
    name: str = typer.Option(..., "--name"),
    description: str | None = typer.Option(None, "--description"),
    selector: list[str] = typer.Option([], "--selector"),
    exclude_selector: list[str] = typer.Option([], "--exclude-selector"),
    render_js: bool = typer.Option(False, "--render-js"),
    interval: int = typer.Option(0, "--interval"),
    min_importance: str = typer.Option("informational", "--min-importance"),
    data_dir: Path = typer.Option(Path(".data"), "--data-dir"),
    allow_private: bool = typer.Option(False, "--allow-private"),
    no_llm: bool = typer.Option(False, "--no-llm"),
    verbose: bool = typer.Option(False, "--verbose"),
) -> None:
    """Register a public page and capture the first snapshot."""

    _configure_logging(verbose)
    monitor = _monitor(data_dir, no_llm=no_llm, allow_private=allow_private)
    page, snapshot = monitor.add_page(
        url=url,
        name=name,
        description=description,
        interval_minutes=interval,
        include_selectors=selector,
        exclude_selectors=exclude_selector,
        render_js=render_js,
        min_importance=min_importance,
    )
    typer.echo(f"Registered {page.page_id} ({page.url}).")
    typer.echo(f"Snapshot {snapshot.snapshot_id} captured at {snapshot.captured_at}.")
    if snapshot.unreliable:
        typer.echo("The snapshot is unreliable. It will not be treated as a content removal.")
        for warning in snapshot.extraction_warnings:
            typer.echo(f"- {warning}")
    else:
        typer.echo("There is no previous snapshot to compare yet.")


@app.command("list")
def list_pages(
    data_dir: Path = typer.Option(Path(".data"), "--data-dir"),
    verbose: bool = typer.Option(False, "--verbose"),
) -> None:
    """List monitored pages."""

    _configure_logging(verbose)
    monitor = _monitor(data_dir, no_llm=True, allow_private=False)
    pages = monitor.db.list_pages()
    if not pages:
        typer.echo("No pages are monitored.")
        return
    for page in pages:
        state = "enabled" if page.enabled else "paused"
        checked = page.last_checked_at or "never"
        typer.echo(f"{page.page_id}\t{state}\t{checked}\t{page.url}\t{page.name}")


@app.command()
def show(
    page: str = typer.Option(..., "--page"),
    data_dir: Path = typer.Option(Path(".data"), "--data-dir"),
) -> None:
    """Show one monitored page."""

    monitor = _monitor(data_dir, no_llm=True, allow_private=False)
    item = monitor.db.resolve_page(page)
    typer.echo(item.model_dump_json(indent=2))


@app.command()
def snapshot(
    page: str = typer.Option(..., "--page"),
    data_dir: Path = typer.Option(Path(".data"), "--data-dir"),
    allow_private: bool = typer.Option(False, "--allow-private"),
    no_llm: bool = typer.Option(True, "--no-llm"),
    verbose: bool = typer.Option(False, "--verbose"),
) -> None:
    """Capture a snapshot without comparing it."""

    _configure_logging(verbose)
    monitor = _monitor(data_dir, no_llm=no_llm, allow_private=allow_private)
    item = monitor.db.resolve_page(page)
    captured = monitor.capture(item)
    typer.echo(f"Snapshot {captured.snapshot_id} status={captured.http_status} unreliable={captured.unreliable}")
    for warning in captured.extraction_warnings:
        typer.echo(f"- {warning}")


@app.command()
def check(
    page: str | None = typer.Option(None, "--page"),
    all_pages: bool = typer.Option(False, "--all"),
    force: bool = typer.Option(False, "--force"),
    data_dir: Path = typer.Option(Path(".data"), "--data-dir"),
    allow_private: bool = typer.Option(False, "--allow-private"),
    no_llm: bool = typer.Option(False, "--no-llm"),
    verbose: bool = typer.Option(False, "--verbose"),
) -> None:
    """Capture current snapshots and report substantive changes."""

    _configure_logging(verbose)
    monitor = _monitor(data_dir, no_llm=no_llm, allow_private=allow_private)
    selected = monitor.db.resolve_page(page) if page else None
    for message in monitor.check(page=selected, all_pages=all_pages, force=force):
        typer.echo(message)


@app.command()
def compare(
    page: str = typer.Option(..., "--page"),
    from_token: str | None = typer.Option(None, "--from"),
    to_token: str | None = typer.Option(None, "--to"),
    report_format: str = typer.Option("markdown", "--format"),
    output: Path | None = typer.Option(None, "--output"),
    data_dir: Path = typer.Option(Path(".data"), "--data-dir"),
    no_llm: bool = typer.Option(False, "--no-llm"),
    min_importance: str | None = typer.Option(None, "--min-importance"),
    verbose: bool = typer.Option(False, "--verbose"),
) -> None:
    """Compare two stored snapshots. Defaults to the latest two."""

    _configure_logging(verbose)
    monitor = _monitor(data_dir, no_llm=no_llm, allow_private=False)
    item = monitor.db.resolve_page(page)
    snapshots = monitor.db.snapshots_for(item.page_id)
    if from_token is None and to_token is None:
        if len(snapshots) < 2:
            raise AgentError("At least two snapshots are required. Capture another snapshot first.")
        current = snapshots[0]
        previous = snapshots[1]
    else:
        previous = monitor.resolve_snapshot(item.page_id, from_token, newest=False)
        current = monitor.resolve_snapshot(item.page_id, to_token, newest=True)
    report = monitor.compare_stored(item, previous, current)
    if min_importance:
        report.substantive_changes = [
            finding
            for finding in report.substantive_changes
            if _keep(finding.importance.value, min_importance)
        ]
    _emit(report, report_format, output)


@app.command("compare-html")
def compare_html_command(
    previous: Path = typer.Option(..., "--previous", exists=True, dir_okay=False),
    current: Path = typer.Option(..., "--current", exists=True, dir_okay=False),
    name: str = typer.Option("Page", "--name"),
    url: str = typer.Option("https://example.com/offline", "--url"),
    previous_at: str = typer.Option("2026-11-28T00:00:00+00:00", "--previous-at"),
    current_at: str = typer.Option("2026-12-05T00:00:00+00:00", "--current-at"),
    report_format: str = typer.Option("markdown", "--format"),
    output: Path | None = typer.Option(None, "--output"),
    no_llm: bool = typer.Option(True, "--no-llm"),
    verbose: bool = typer.Option(False, "--verbose"),
) -> None:
    """Compare two local HTML files. Nothing is fetched."""

    _configure_logging(verbose)
    report = compare_html(
        previous.read_text(encoding="utf-8"),
        current.read_text(encoding="utf-8"),
        page_name=name,
        url=url,
        previous_at=previous_at,
        current_at=current_at,
        settings=_settings(no_llm=no_llm, allow_private=False),
        generated_at=utc_now(),
    )
    _emit(report, report_format, output)


@app.command()
def history(
    page: str = typer.Option(..., "--page"),
    data_dir: Path = typer.Option(Path(".data"), "--data-dir"),
) -> None:
    """List stored snapshots for a page."""

    monitor = _monitor(data_dir, no_llm=True, allow_private=False)
    item = monitor.db.resolve_page(page)
    snapshots = monitor.db.snapshots_for(item.page_id)
    if not snapshots:
        typer.echo("No snapshots.")
        return
    for snap in snapshots:
        typer.echo(
            f"{snap.snapshot_id}\t{snap.captured_at}\tstatus={snap.http_status}\t"
            f"hash={snap.content_hash[:12]}\tunreliable={snap.unreliable}\tunchanged={snap.unchanged}"
        )


@app.command()
def report(
    session: str = typer.Option(..., "--session"),
    report_format: str = typer.Option("markdown", "--format"),
    output: Path | None = typer.Option(None, "--output"),
    data_dir: Path = typer.Option(Path(".data"), "--data-dir"),
) -> None:
    """Show a stored comparison. Use --session latest for the newest one."""

    monitor = _monitor(data_dir, no_llm=True, allow_private=False)
    if session == "latest":
        stored = monitor.db.latest_comparison()
    else:
        stored = monitor.db.get_comparison(session)
    if stored is None:
        raise AgentError(f"No comparison matches {session!r}.")
    _emit(stored, report_format, output)


@app.command()
def pause(
    page: str = typer.Option(..., "--page"),
    data_dir: Path = typer.Option(Path(".data"), "--data-dir"),
) -> None:
    """Pause monitoring. Snapshots are kept."""

    monitor = _monitor(data_dir, no_llm=True, allow_private=False)
    item = monitor.db.resolve_page(page)
    item.enabled = False
    item.status = "paused"
    monitor.db.update_page(item)
    typer.echo(f"Paused {item.page_id}.")


@app.command()
def resume(
    page: str = typer.Option(..., "--page"),
    data_dir: Path = typer.Option(Path(".data"), "--data-dir"),
) -> None:
    """Resume a paused page."""

    monitor = _monitor(data_dir, no_llm=True, allow_private=False)
    item = monitor.db.resolve_page(page)
    item.enabled = True
    item.status = "active"
    item.removed_at = None
    monitor.db.update_page(item)
    typer.echo(f"Resumed {item.page_id}.")


@app.command()
def remove(
    page: str = typer.Option(..., "--page"),
    data_dir: Path = typer.Option(Path(".data"), "--data-dir"),
) -> None:
    """Stop monitoring a page. Historical snapshots are kept."""

    monitor = _monitor(data_dir, no_llm=True, allow_private=False)
    item = monitor.db.resolve_page(page)
    item.enabled = False
    item.status = "removed"
    item.removed_at = utc_now()
    monitor.db.update_page(item)
    typer.echo(f"Removed {item.page_id} from monitoring. Snapshots were kept.")


@app.command()
def evaluate(
    manifest: Path = typer.Argument(..., exists=True, dir_okay=False),
) -> None:
    """Score a labeled before-and-after manifest."""

    typer.echo(format_evaluation(evaluate_manifest(manifest)))


def _keep(level: str, minimum: str) -> bool:
    from web_change_agent.monitoring.rules import meets_importance

    return meets_importance(level, minimum)


def _emit(report, report_format: str, output: Path | None) -> None:
    if report_format not in {"markdown", "json"}:
        raise AgentError("--format must be markdown or json.")
    text = render_markdown(report) if report_format == "markdown" else render_json(report)
    if output is not None:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(text, encoding="utf-8")
        typer.echo(f"Wrote {output}")
        return
    typer.echo(text)
