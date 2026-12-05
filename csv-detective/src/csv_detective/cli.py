"""Typer commands. A test command is never required. Analysis reads the CSV locally."""

from __future__ import annotations

import logging
from pathlib import Path

import typer

from csv_detective.config import AnalysisSettings, load_dotenv
from csv_detective.errors import DetectiveError
from csv_detective.evaluation import evaluate_manifest, format_evaluation
from csv_detective.pipeline import analyze_file, compare_files, inspect_file
from csv_detective.reporting.csv_exporter import export_issues, export_outliers
from csv_detective.reporting.report_generator import render
from csv_detective.storage.session_store import SessionStore

app = typer.Typer(add_completion=False, no_args_is_help=True)
_PROJECT = Path(__file__).resolve().parents[2]


def main(argv: list[str] | None = None) -> int:
    try:
        app(args=argv, standalone_mode=False)
    except DetectiveError as exc:
        typer.echo(str(exc), err=True)
        return 2
    except typer.Exit as exc:
        return int(exc.exit_code or 0)
    return 0


@app.command()
def inspect(
    csv_file: Path = typer.Argument(..., exists=True, dir_okay=False, readable=True),
    delimiter: str | None = typer.Option(None, "--delimiter"),
    encoding: str | None = typer.Option(None, "--encoding"),
    max_rows: int = typer.Option(100_000, "--max-rows"),
) -> None:
    """Show the shape, types, and parsing warnings."""

    settings = _settings(delimiter=delimiter, encoding=encoding, max_rows=max_rows)
    typer.echo(inspect_file(csv_file, settings))


@app.command()
def analyze(
    csv_file: Path = typer.Argument(..., exists=True, dir_okay=False, readable=True),
    delimiter: str | None = typer.Option(None, "--delimiter"),
    encoding: str | None = typer.Option(None, "--encoding"),
    date_column: str | None = typer.Option(None, "--date-column"),
    target_column: str | None = typer.Option(None, "--target-column"),
    group_column: str | None = typer.Option(None, "--group-column"),
    key: str | None = typer.Option(None, "--key"),
    column_type: list[str] = typer.Option([], "--column-type"),
    outlier_method: str = typer.Option("iqr", "--outlier-method"),
    outlier_threshold: float | None = typer.Option(None, "--outlier-threshold"),
    correlation_threshold: float = typer.Option(0.7, "--correlation-threshold"),
    rare_threshold: float = typer.Option(0.05, "--rare-threshold"),
    missing_threshold: float = typer.Option(0.2, "--missing-threshold"),
    max_rows: int = typer.Option(100_000, "--max-rows"),
    sample_size: int | None = typer.Option(None, "--sample-size"),
    seed: int = typer.Option(0, "--seed"),
    report_format: str = typer.Option("markdown", "--format", "--report-format"),
    output: Path | None = typer.Option(None, "--output"),
    export_outliers_path: Path | None = typer.Option(None, "--export-outliers"),
    export_issues_path: Path | None = typer.Option(None, "--export-issues"),
    no_llm: bool = typer.Option(False, "--no-llm"),
    non_negative: list[str] = typer.Option([], "--non-negative"),
    redact_column: list[str] = typer.Option([], "--redact-column"),
    show_rows: bool = typer.Option(False, "--show-rows"),
    session_dir: Path = typer.Option(Path(".sessions"), "--session-dir"),
    verbose: bool = typer.Option(False, "--verbose"),
) -> None:
    """Profile a CSV and write findings from the calculated evidence."""

    _configure_logging(verbose)
    settings = _settings(
        delimiter=delimiter,
        encoding=encoding,
        date_column=date_column,
        target_column=target_column,
        group_column=group_column,
        key=key,
        column_type=column_type,
        outlier_method=outlier_method,
        outlier_threshold=outlier_threshold,
        correlation_threshold=correlation_threshold,
        rare_threshold=rare_threshold,
        missing_threshold=missing_threshold,
        max_rows=max_rows,
        sample_size=sample_size,
        seed=seed,
        no_llm=no_llm,
        non_negative=non_negative,
        redact_column=redact_column,
        show_rows=show_rows,
    )
    _validate(settings, report_format)
    report = analyze_file(csv_file, settings, SessionStore(session_dir))
    text = render(report, report_format)
    if output:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(text, encoding="utf-8")
    else:
        typer.echo(text)
    if export_outliers_path:
        export_outliers(report, export_outliers_path)
    if export_issues_path:
        export_issues(report, export_issues_path)


@app.command()
def compare(
    left: Path = typer.Argument(..., exists=True, dir_okay=False, readable=True),
    right: Path = typer.Argument(..., exists=True, dir_okay=False, readable=True),
    key: str | None = typer.Option(None, "--key"),
    delimiter: str | None = typer.Option(None, "--delimiter"),
    encoding: str | None = typer.Option(None, "--encoding"),
    report_format: str = typer.Option("markdown", "--format", "--report-format"),
    output: Path | None = typer.Option(None, "--output"),
    session_dir: Path = typer.Option(Path(".sessions"), "--session-dir"),
    max_rows: int = typer.Option(100_000, "--max-rows"),
) -> None:
    """Compare two CSV files. Pass --key when rows have a stable identity."""

    settings = _settings(delimiter=delimiter, encoding=encoding, key=key, max_rows=max_rows, no_llm=True)
    _validate(settings, report_format)
    report = compare_files(left, right, settings, SessionStore(session_dir))
    text = render(report, report_format)
    if output:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(text, encoding="utf-8")
    else:
        typer.echo(text)


@app.command()
def report(
    session: str = typer.Option("latest", "--session"),
    report_format: str = typer.Option("markdown", "--format"),
    session_dir: Path = typer.Option(Path(".sessions"), "--session-dir"),
    output: Path | None = typer.Option(None, "--output"),
) -> None:
    """Print a stored analysis."""

    if report_format not in {"markdown", "json"}:
        raise DetectiveError("format must be markdown or json.")
    stored = SessionStore(session_dir).load(session)
    text = render(stored, report_format)
    if output:
        output.write_text(text, encoding="utf-8")
    else:
        typer.echo(text)


@app.command()
def discard(
    session: str = typer.Option("latest", "--session"),
    session_dir: Path = typer.Option(Path(".sessions"), "--session-dir"),
) -> None:
    """Delete a stored analysis session."""

    removed = SessionStore(session_dir).discard(session)
    typer.echo(f"Deleted session {removed}.")


@app.command()
def evaluate(
    manifest: Path = typer.Argument(..., exists=True, dir_okay=False),
) -> None:
    """Score labeled example datasets."""

    typer.echo(format_evaluation(evaluate_manifest(manifest, AnalysisSettings(no_llm=True))))


def _settings(**kwargs: object) -> AnalysisSettings:
    load_dotenv(_PROJECT / ".env")
    column_types = {}
    for item in kwargs.pop("column_type", []) or []:
        if "=" not in str(item):
            raise DetectiveError("--column-type must look like units=numeric.")
        name, value = str(item).split("=", 1)
        column_types[name] = value
    settings = AnalysisSettings(
        delimiter=kwargs.get("delimiter"),  # type: ignore[arg-type]
        encoding=kwargs.get("encoding"),  # type: ignore[arg-type]
        date_column=kwargs.get("date_column"),  # type: ignore[arg-type]
        target_column=kwargs.get("target_column"),  # type: ignore[arg-type]
        group_column=kwargs.get("group_column"),  # type: ignore[arg-type]
        key_column=kwargs.get("key"),  # type: ignore[arg-type]
        column_types=column_types,
        outlier_method=str(kwargs.get("outlier_method") or "iqr"),
        outlier_threshold=kwargs.get("outlier_threshold"),  # type: ignore[arg-type]
        correlation_threshold=float(kwargs.get("correlation_threshold") if kwargs.get("correlation_threshold") is not None else 0.7),
        rare_category_threshold=float(kwargs.get("rare_threshold") if kwargs.get("rare_threshold") is not None else 0.05),
        high_missing_threshold=float(kwargs.get("missing_threshold") if kwargs.get("missing_threshold") is not None else 0.2),
        max_rows=int(kwargs.get("max_rows") or 100_000),
        sample_size=kwargs.get("sample_size"),  # type: ignore[arg-type]
        seed=int(kwargs.get("seed") or 0),
        no_llm=bool(kwargs.get("no_llm")),
        non_negative_columns=tuple(kwargs.get("non_negative") or ()),
        redact_columns=tuple(kwargs.get("redact_column") or ()),
        show_rows=bool(kwargs.get("show_rows")),
    )
    settings.apply_environment()
    return settings


def _validate(settings: AnalysisSettings, report_format: str) -> None:
    if report_format not in {"markdown", "json"}:
        raise DetectiveError("format must be markdown or json.")
    if settings.outlier_method not in {"iqr", "zscore", "modified_zscore", "all"}:
        raise DetectiveError("outlier method must be iqr, zscore, modified_zscore, or all.")
    if settings.max_rows < 1:
        raise DetectiveError("--max-rows must be at least 1.")


def _configure_logging(verbose: bool) -> None:
    logging.basicConfig(level=logging.DEBUG if verbose else logging.INFO, format="%(levelname)s %(name)s %(message)s")
