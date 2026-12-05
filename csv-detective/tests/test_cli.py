"""The command line runs the same pipeline."""

from pathlib import Path

from typer.testing import CliRunner

from csv_detective.cli import app

runner = CliRunner()


def test_analyze_writes_markdown_and_json(tmp_path: Path) -> None:
    markdown = tmp_path / "report.md"
    result = runner.invoke(
        app,
        [
            "analyze",
            "examples/sales/sales.csv",
            "--no-llm",
            "--format",
            "markdown",
            "--output",
            str(markdown),
            "--session-dir",
            str(tmp_path / "sessions"),
            "--export-outliers",
            str(tmp_path / "outliers.csv"),
        ],
    )
    assert result.exit_code == 0, result.output
    assert "Unusual" in markdown.read_text(encoding="utf-8")
    json_result = runner.invoke(
        app,
        [
            "report",
            "--session",
            "latest",
            "--format",
            "json",
            "--session-dir",
            str(tmp_path / "sessions"),
        ],
    )
    assert json_result.exit_code == 0, json_result.output
    assert "finding_id" in json_result.output


def test_inspect_and_compare(tmp_path: Path) -> None:
    inspected = runner.invoke(app, ["inspect", "examples/sales/sales.csv"])
    assert inspected.exit_code == 0, inspected.output
    assert "units: numeric" in inspected.output
    compared = runner.invoke(
        app,
        [
            "compare",
            "examples/compare/january.csv",
            "examples/compare/february.csv",
            "--key",
            "id",
            "--session-dir",
            str(tmp_path / "sessions"),
        ],
    )
    assert compared.exit_code == 0, compared.output
    assert "matched on id" in compared.output
