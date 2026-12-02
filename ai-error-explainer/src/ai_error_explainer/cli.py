"""Typer commands for inspection, diagnosis, patching, and reports.

Annotations stay eager. Typer 0.12 treats postponed annotations as flags.
"""

import logging
import sys
from pathlib import Path

import click
import typer

from ai_error_explainer.config import Settings
from ai_error_explainer.errors import ExplainerError
from ai_error_explainer.evaluation import evaluate_manifest, package_root, render_evaluation
from ai_error_explainer.pipeline import (
    apply_patch,
    diagnose,
    discard_session,
    inspect_project,
    load_session,
    propose_fix,
    verify_session,
)
from ai_error_explainer.reporting.report_generator import render_report

app = typer.Typer(
    name="ai-error-explainer",
    help=(
        "Propose a reproducible fix for a failing pytest test and show the evidence that it works. "
        "Tests run only with --execution workspace or --execution docker."
    ),
    no_args_is_help=True,
)


def main(argv: list[str] | None = None) -> int:
    _configure_stdio()
    try:
        app(args=argv, standalone_mode=False)
    except ExplainerError as exc:
        typer.echo(f"Error: {exc}", err=True)
        return 2
    except click.exceptions.Exit as exc:
        return int(exc.exit_code or 0)
    except click.ClickException as exc:
        exc.show()
        return int(exc.exit_code or 2)
    return 0


@app.command()
def inspect(
    project: Path = typer.Option(..., "--project", exists=True, file_okay=False, help="Project root."),
    max_files: int = typer.Option(200, "--max-files", help="Maximum files to index."),
    verbose: bool = typer.Option(False, "--verbose", help="Print execution logs."),
) -> None:
    """List Python files, tests, and dependency metadata."""

    _configure_logging(verbose)
    typer.echo(inspect_project(project, max_files=max_files))


@app.command("diagnose")
def diagnose_cmd(
    project: Path = typer.Option(..., "--project", exists=True, file_okay=False, help="Project root."),
    traceback: Path | None = typer.Option(None, "--traceback", help="File containing the failure output."),
    test_command: str | None = typer.Option(None, "--test-command", help="pytest or python command to reproduce."),
    test_target: str | None = typer.Option(None, "--test-target", help="pytest node id or path."),
    timeout: float = typer.Option(30, "--timeout", help="Maximum seconds for each test command."),
    max_files: int = typer.Option(200, "--max-files", help="Maximum files to index."),
    auto_apply: bool = typer.Option(
        False,
        "--auto-apply",
        help="Apply the proposed patch in the isolated workspace without a separate apply command.",
    ),
    no_patch: bool = typer.Option(False, "--no-patch", help="Diagnosis only. Do not propose a patch."),
    report_format: str = typer.Option("markdown", "--format", help="markdown or json."),
    provider: str | None = typer.Option(None, "--provider", help="heuristic or xai."),
    model: str | None = typer.Option(None, "--model", help="Model id when the provider is xai."),
    execution: str = typer.Option(
        "none",
        "--execution",
        help="none, workspace, or docker. none does not run project code.",
    ),
    session_dir: Path | None = typer.Option(None, "--session-dir", help="Where to store the session."),
    verbose: bool = typer.Option(False, "--verbose", help="Print execution logs."),
) -> None:
    """Diagnose a pasted traceback or a test command."""

    _configure_logging(verbose)
    report = diagnose(
        project,
        traceback_path=traceback,
        test_command=test_command,
        test_target=test_target,
        timeout=timeout,
        max_files=max_files,
        auto_apply=auto_apply,
        no_patch=no_patch,
        execution=execution,
        settings=_settings(provider, model),
        session_dir=session_dir,
    )
    _emit(report, report_format)


@app.command("propose-fix")
def propose_fix_cmd(
    session: str = typer.Option("latest", "--session", help="Session id or latest."),
    session_dir: Path | None = typer.Option(None, "--session-dir"),
    report_format: str = typer.Option("markdown", "--format"),
    provider: str | None = typer.Option(None, "--provider"),
    model: str | None = typer.Option(None, "--model"),
    verbose: bool = typer.Option(False, "--verbose"),
) -> None:
    """Propose a patch for an existing session without running tests."""

    _configure_logging(verbose)
    report = propose_fix(session, session_dir=session_dir, settings=_settings(provider, model))
    _emit(report, report_format)


@app.command()
def apply(
    session: str = typer.Option("latest", "--session", help="Session id or latest."),
    session_dir: Path | None = typer.Option(None, "--session-dir"),
    report_format: str = typer.Option("markdown", "--format"),
    verbose: bool = typer.Option(False, "--verbose"),
) -> None:
    """Apply the stored patch in the isolated workspace. This does not run tests."""

    _configure_logging(verbose)
    report = apply_patch(session, session_dir=session_dir)
    _emit(report, report_format)


@app.command()
def verify(
    session: str = typer.Option("latest", "--session"),
    scope: str = typer.Option("targeted", "--scope", help="targeted, regression, or full."),
    execution: str | None = typer.Option(
        None,
        "--execution",
        help="workspace or docker. Required when the session was diagnosis-only.",
    ),
    session_dir: Path | None = typer.Option(None, "--session-dir"),
    report_format: str = typer.Option("markdown", "--format"),
    verbose: bool = typer.Option(False, "--verbose"),
) -> None:
    """Run the failing test, and optionally its neighbors, in the isolated workspace."""

    _configure_logging(verbose)
    report = verify_session(session, scope=scope, execution=execution, session_dir=session_dir)
    _emit(report, report_format)


@app.command()
def report(
    session: str = typer.Option("latest", "--session"),
    report_format: str = typer.Option("markdown", "--format", help="markdown or json."),
    session_dir: Path | None = typer.Option(None, "--session-dir"),
    verbose: bool = typer.Option(False, "--verbose"),
) -> None:
    """Print the stored diagnosis report."""

    _configure_logging(verbose)
    data = load_session(session, session_dir=session_dir)
    _emit(data.report, report_format)


@app.command()
def discard(
    session: str = typer.Option("latest", "--session"),
    session_dir: Path | None = typer.Option(None, "--session-dir"),
    report_format: str = typer.Option("markdown", "--format"),
    verbose: bool = typer.Option(False, "--verbose"),
) -> None:
    """Delete the isolated workspace and clear any verified claim."""

    _configure_logging(verbose)
    stored = discard_session(session, session_dir=session_dir)
    _emit(stored, report_format)


@app.command()
def evaluate(
    manifest: Path = typer.Option(
        None,
        "--manifest",
        help="Fixture manifest. Defaults to examples/manifest.json.",
    ),
    execution: str = typer.Option("workspace", "--execution", help="workspace or docker."),
    session_dir: Path = typer.Option(
        Path(".ai-error-explainer") / "evaluation",
        "--session-dir",
        help="Directory for evaluation sessions.",
    ),
    timeout: float = typer.Option(45, "--timeout"),
    verbose: bool = typer.Option(False, "--verbose"),
) -> None:
    """Run the bundled fixtures and print accuracy, patch, and verification checks."""

    _configure_logging(verbose)
    chosen = manifest or (package_root() / "examples" / "manifest.json")
    outcome = evaluate_manifest(chosen, session_dir, execution=execution, timeout=timeout)
    typer.echo(render_evaluation(outcome))


def _emit(stored, report_format: str) -> None:
    if report_format not in {"markdown", "json"}:
        raise ExplainerError("--format must be markdown or json.")
    typer.echo(render_report(stored, report_format))


def _settings(provider: str | None, model: str | None) -> Settings:
    return Settings.from_env(provider=provider, model=model)


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            reconfigure(encoding="utf-8", errors="replace")


def _configure_logging(verbose: bool) -> None:
    logging.basicConfig(
        level=logging.INFO if verbose else logging.WARNING,
        format="%(levelname)s %(name)s: %(message)s",
        force=True,
    )
