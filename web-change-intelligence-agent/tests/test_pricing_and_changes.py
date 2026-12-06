from pathlib import Path

from web_change_agent.comparison.numbers import extract_numeric_changes, percent_change
from web_change_agent.extraction.extractor import extract_html
from web_change_agent.pipeline import compare_html
from decimal import Decimal

ROOT = Path(__file__).resolve().parents[1]


def _html(folder: str, name: str) -> str:
    return (ROOT / "examples" / folder / name).read_text(encoding="utf-8")


def test_price_percent_is_calculated() -> None:
    changes = extract_numeric_changes("€10 per month", "€12 per month")
    assert len(changes) == 1
    assert changes[0].previous_value == 10
    assert changes[0].current_value == 12
    assert changes[0].percent_change == 20
    assert changes[0].direction == "increase"
    assert percent_change(Decimal("10"), Decimal("12")) == Decimal("20")
    assert changes[0].calculation == "(12 - 10) / abs(10) * 100 = 20%"


def test_zero_base_has_no_percentage() -> None:
    changes = extract_numeric_changes("€0 per month", "€5 per month")
    assert changes[0].percent_change is None
    assert "not calculated" in changes[0].calculation


def test_pricing_fixture_matches_the_spec() -> None:
    report = compare_html(
        _html("pricing", "before.html"),
        _html("pricing", "after.html"),
        page_name="Example Pricing",
        url="https://example.com/pricing",
    )
    assert report.unreliable is False
    assert len(report.substantive_changes) == 2
    price, feature = report.substantive_changes
    assert price.summary == "Starter pricing increased"
    assert price.importance.value == "high"
    assert price.category == "pricing"
    assert price.numeric_changes[0].percent_change == 20
    assert "€10" in price.explanation
    assert "€12" in price.explanation
    assert "20% increase" in price.explanation
    assert "remain unchanged" in price.explanation
    assert price.evidence[0].previous_text == "€10 per month"
    assert price.evidence[0].current_text == "€12 per month"
    assert "Starter Plan" in (price.evidence[0].previous_snapshot_id and price.section)
    assert feature.summary == "New Professional feature"
    assert feature.importance.value == "medium"
    assert feature.category == "product_features"
    assert feature.change_type.value == "added"
    assert "Advanced analytics included" in (feature.evidence[0].current_text or "")
    assert "newly documented" in feature.explanation
    assert "newly introduced" not in feature.explanation.replace("newly introduced or simply newly documented", "")
    reasons = {item.reason for item in report.ignored_changes}
    assert {"dynamic_timestamp", "navigation", "whitespace", "tracking_parameter"} <= reasons
    assert "later retrieval time" in report.observation
    assert "not a legal" in " ".join(report.limitations)


def test_small_numeric_edit_is_not_cosmetic() -> None:
    report = compare_html(_html("policy", "before.html"), _html("policy", "after.html"), page_name="Cancellation policy")
    assert len(report.substantive_changes) == 1
    finding = report.substantive_changes[0]
    assert finding.category == "policy"
    assert finding.importance.value == "high"
    assert finding.numeric_changes[0].previous_raw.startswith("30")
    assert finding.numeric_changes[0].current_raw.startswith("14")
    assert finding.numeric_changes[0].direction == "decrease"


def test_api_and_version_changes_are_separate_findings() -> None:
    report = compare_html(_html("api", "before.html"), _html("api", "after.html"), page_name="Users API")
    categories = {finding.category for finding in report.substantive_changes}
    assert categories == {"api", "technical"}
    api = next(finding for finding in report.substantive_changes if finding.category == "api")
    technical = next(finding for finding in report.substantive_changes if finding.category == "technical")
    assert api.importance.value == "high"
    assert api.numeric_changes[0].previous_value == 100
    assert api.numeric_changes[0].current_value == 25
    assert technical.numeric_changes[0].previous_raw == "3.10"
    assert technical.numeric_changes[0].current_raw == "3.12"
    assert technical.numeric_changes[0].percent_change is None


def test_discontinued_service_is_critical_and_not_a_guess() -> None:
    report = compare_html(_html("removal", "before.html"), _html("removal", "after.html"))
    assert len(report.substantive_changes) == 1
    finding = report.substantive_changes[0]
    assert finding.importance.value == "critical"
    assert finding.category == "availability"
    assert "discontinued" in (finding.evidence[0].current_text or "")


def test_noise_only_page_has_no_substantive_changes() -> None:
    report = compare_html(_html("noise", "before.html"), _html("noise", "after.html"))
    assert report.substantive_changes == []
    reasons = {item.reason for item in report.ignored_changes}
    assert {"dynamic_timestamp", "navigation", "whitespace", "tracking_parameter"} <= reasons


def test_empty_extraction_is_not_reported_as_removal() -> None:
    report = compare_html(_html("empty", "before.html"), _html("empty", "after.html"))
    assert report.unreliable
    assert report.substantive_changes == []
    assert any("not reported as a removal" in warning or "empty" in warning.lower() for warning in report.extraction_warnings)


def test_related_price_edits_are_one_finding() -> None:
    previous = """
    <html><head><title>Pricing</title></head><body><main>
    <h2>Pricing</h2>
    <p>€10 per month</p>
    <p>€100 per year</p>
    <p>Prices exclude VAT.</p>
    </main></body></html>
    """
    current = """
    <html><head><title>Pricing</title></head><body><main>
    <h2>Pricing</h2>
    <p>€12 per month</p>
    <p>€120 per year</p>
    <p>Prices include VAT.</p>
    </main></body></html>
    """
    report = compare_html(previous, current, page_name="Pricing")
    pricing = [finding for finding in report.substantive_changes if finding.category == "pricing"]
    assert len(pricing) == 1
    assert len(pricing[0].evidence) == 3
    assert {change.percent_change for change in pricing[0].numeric_changes} == {20}


def test_include_selector_and_failed_selector() -> None:
    html = _html("pricing", "before.html")
    selected = extract_html(html, include_selectors=["h2"])
    assert selected.blocks
    assert all(block.kind == "heading" for block in selected.blocks)
    empty = extract_html(html, include_selectors=["#missing"])
    assert empty.unreliable
    assert any("matched no elements" in warning for warning in empty.warnings)


def test_table_row_change_is_detected() -> None:
    previous = "<html><body><table><tr><th>Plan</th><th>Price</th></tr><tr><td>Starter</td><td>€10</td></tr></table></body></html>"
    current = "<html><body><table><tr><th>Plan</th><th>Price</th></tr><tr><td>Starter</td><td>€12</td></tr></table></body></html>"
    report = compare_html(previous, current)
    assert len(report.substantive_changes) == 1
    assert report.substantive_changes[0].category == "pricing"
    assert report.substantive_changes[0].numeric_changes[0].percent_change == 20
