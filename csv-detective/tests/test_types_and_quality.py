"""Types, identifiers, missing values, duplicates, and categories."""

from pathlib import Path

from csv_detective.config import AnalysisSettings
from csv_detective.pipeline import analyze_file
from csv_detective.profiling.type_inference import infer_type
import pandas as pd


def test_customer_id_is_not_numeric() -> None:
    series = pd.Series(["1001", "1002", "1003"])
    assert infer_type(series, "customer_id").value == "identifier"
    assert infer_type(series, "units").value == "numeric"


def test_override_changes_the_inferred_type() -> None:
    series = pd.Series(["10", "11", "12"])
    assert infer_type(series, "units", "categorical").value == "categorical"


def test_customers_quality_findings() -> None:
    report = analyze_file(Path("examples/customers/customers.csv"), AnalysisSettings(no_llm=True))
    methods = {(finding.method, tuple(finding.affected_columns)) for finding in report.findings}
    assert ("duplicate_identifier", ("customer_id",)) in methods
    assert ("missing_rate", ("email",)) in methods
    assert ("category_case", ("region",)) in methods
    assert ("category_whitespace", ("region",)) in methods
    assert not any(finding.category.value == "outlier" and "customer_id" in finding.affected_columns for finding in report.findings)


def test_negative_values_are_not_invalid_without_a_rule(tmp_path: Path) -> None:
    path = tmp_path / "temps.csv"
    path.write_text("city,temperature\nNorth,-3\nSouth,4\nEast,5\nWest,1\n", encoding="utf-8")
    report = analyze_file(path, AnalysisSettings(no_llm=True))
    assert not any(finding.method == "configured_non_negative" for finding in report.findings)
    flagged = analyze_file(path, AnalysisSettings(no_llm=True, non_negative_columns=("temperature",)))
    assert any(finding.method == "configured_non_negative" for finding in flagged.findings)


def test_mixed_types_are_reported() -> None:
    report = analyze_file(Path("examples/inventory/inventory.csv"), AnalysisSettings(no_llm=True))
    assert any(finding.method == "mixed_type" and "quantity" in finding.affected_columns for finding in report.findings)
    assert any(finding.method == "category_case" and "status" in finding.affected_columns for finding in report.findings)
