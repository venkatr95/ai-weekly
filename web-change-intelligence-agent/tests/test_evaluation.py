from pathlib import Path

from web_change_agent.evaluation import evaluate_manifest

ROOT = Path(__file__).resolve().parents[1]


def test_labeled_fixtures_score_cleanly() -> None:
    result = evaluate_manifest(ROOT / "examples" / "manifest.json")
    totals = result["totals"]
    assert isinstance(totals, dict)
    for name in (
        "substantive_recall",
        "substantive_precision",
        "evidence_accuracy",
        "noise_suppression",
        "classification_accuracy",
        "importance_agreement",
        "extraction_reliability",
    ):
        values = totals[name]
        assert isinstance(values, dict)
        assert values["total"] > 0
        assert values["hit"] == values["total"]
