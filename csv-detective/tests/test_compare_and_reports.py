"""Comparison, reports, sessions, and explanation checks."""

from pathlib import Path

from csv_detective.ai.explanation_generator import apply_explanations, faithful
from csv_detective.config import AnalysisSettings
from csv_detective.pipeline import analyze_file, compare_files
from csv_detective.reporting.csv_exporter import export_outliers
from csv_detective.reporting.report_generator import render
from csv_detective.schemas.finding import Finding, FindingCategory, Severity
from csv_detective.storage.session_store import SessionStore


def test_compare_with_and_without_a_key() -> None:
    left = Path("examples/compare/january.csv")
    right = Path("examples/compare/february.csv")
    keyed = compare_files(left, right, AnalysisSettings(key_column="id", no_llm=True))
    assert keyed.comparison is not None
    assert keyed.comparison.added_rows == 1
    assert keyed.comparison.changed_rows == 1
    assert keyed.comparison.removed_rows == 0
    unkeyed = compare_files(left, right, AnalysisSettings(no_llm=True))
    assert unkeyed.comparison is not None
    assert "cannot be established" in unkeyed.comparison.key_note


def test_json_and_outlier_export(tmp_path: Path) -> None:
    report = analyze_file(Path("examples/sales/sales.csv"), AnalysisSettings(no_llm=True))
    payload = render(report, "json")
    assert '"finding_id"' in payload
    destination = tmp_path / "outliers.csv"
    export_outliers(report, destination)
    text = destination.read_text(encoding="utf-8")
    assert "units" in text
    assert "8" in text


def test_session_round_trip_and_delete(tmp_path: Path) -> None:
    store = SessionStore(tmp_path)
    report = analyze_file(Path("examples/sales/sales.csv"), AnalysisSettings(no_llm=True), store)
    loaded = store.load("latest")
    assert loaded.session_id == report.session_id
    assert store.discard("latest") == report.session_id
    assert store.latest_id() is None


def test_invented_model_number_is_discarded() -> None:
    finding = Finding(
        finding_id="outlier-units-iqr",
        category=FindingCategory.outlier,
        severity=Severity.medium,
        title="Unusual units value",
        description="Row 8 has units 100.",
        affected_columns=["units"],
        affected_rows=[8],
        method="iqr",
        calculated_values={"median": 10, "flagged_values": [100]},
        sample_size=8,
    )
    assert faithful("The value 100 on row 8 is outside the fence. The median is 10.", finding)
    assert not faithful("The value 99999 on row 8 was caused by a promotion.", finding)

    def transport(url: str, payload: dict, api_key: str, timeout: float) -> dict:
        assert api_key == "test-key"
        assert url.endswith("/responses")
        assert "sales.csv" not in payload["input"][1]["content"]
        return {
            "output": [
                {
                    "type": "message",
                    "content": [
                        {
                            "type": "output_text",
                            "text": '{"explanations":[{"finding_id":"outlier-units-iqr","explanation":"Row 8 is actually 99999."}]}',
                        }
                    ],
                }
            ]
        }

    settings = AnalysisSettings(provider="xai", xai_api_key="test-key", no_llm=False)
    updated, notes = apply_explanations([finding], settings, transport)
    assert updated[0].explanation == finding.description
    assert notes


def test_no_llm_ignores_the_provider() -> None:
    finding = Finding(
        finding_id="x",
        category=FindingCategory.overview,
        severity=Severity.low,
        title="Note",
        description="No calculated surprise.",
        method="note",
        sample_size=1,
    )
    settings = AnalysisSettings(provider="xai", xai_api_key="test-key", no_llm=True)
    updated, notes = apply_explanations([finding], settings, lambda *args: {"output_text": "{}"})
    assert updated[0].explanation == "No calculated surprise."
    assert notes == []
