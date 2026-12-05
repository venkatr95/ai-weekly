"""The sales sample is calculated from the file, including original row 8."""

from pathlib import Path

from csv_detective.config import AnalysisSettings
from csv_detective.pipeline import analyze_file
from csv_detective.reporting.markdown_report import render_markdown

SALES = Path("examples/sales/sales.csv")


def test_sales_findings_match_the_sample() -> None:
    report = analyze_file(SALES, AnalysisSettings(no_llm=True))
    units = next(finding for finding in report.findings if finding.method == "iqr" and finding.affected_columns == ["units"])
    assert units.affected_rows == [8]
    assert units.calculated_values["median"] == 10
    assert units.calculated_values["flagged_values"] == [100.0]
    relationship = next(finding for finding in report.findings if finding.method == "pearson")
    assert set(relationship.affected_columns) == {"units", "revenue"}
    assert relationship.calculated_values["constant_ratio"] == 10
    assert any("not establish causation" in note for note in relationship.limitations)
    history = next(finding for finding in report.findings if finding.method == "insufficient_history")
    assert history.calculated_values["record_count"] == 8
    assert "exploratory" in history.description
    assert not any(finding.method == "category_similarity" for finding in report.findings)
    text = render_markdown(report)
    assert "Row" in text or "row" in text
    assert "does not establish causation" in text
    assert "not automatically an error" in text.lower() or "not a data error" in text.lower()


def test_questions_name_real_columns() -> None:
    report = analyze_file(
        SALES,
        AnalysisSettings(no_llm=True, group_column="region", target_column="revenue"),
    )
    columns = {column.name for column in report.dataset_profile.columns}
    assert report.suggested_questions
    for question in report.suggested_questions:
        assert set(question.required_columns).issubset(columns)
        assert question.rationale
        assert question.analysis_method
