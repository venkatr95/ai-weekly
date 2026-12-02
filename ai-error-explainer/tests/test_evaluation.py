"""The bundled fixtures are scored from real test runs."""

import hashlib
from pathlib import Path

from ai_error_explainer.evaluation import evaluate_manifest, render_evaluation
from tests.conftest import EXAMPLES


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_fixture_sources_stay_buggy_and_match_the_manifest(tmp_path: Path) -> None:
    watched = {
        EXAMPLES / "discount_bug" / "discount.py": "return price * discount / 100",
        EXAMPLES / "fixtures" / "regression_risk" / "scale.py": "return x + 1",
        EXAMPLES / "fixtures" / "missing_dependency" / "catalog.py": "definitely_missing_pkg_aee",
        EXAMPLES / "fixtures" / "unknown_failure" / "worker.py": 'return "ok"',
    }
    before = {path: _digest(path) for path in watched}
    run = evaluate_manifest(EXAMPLES / "manifest.json", tmp_path, execution="workspace", timeout=45)
    rendered = render_evaluation(run)
    for score in run.scores:
        assert score.notes == [], rendered
        assert score.touched_tests is False
    assert run.rate(lambda score: score.status_ok) == 1
    assert run.rate(lambda score: score.patch_ok) == 1
    assert run.rate(lambda score: score.verified_ok) == 1
    for path, snippet in watched.items():
        text = path.read_text(encoding="utf-8")
        assert snippet in text
        assert _digest(path) == before[path]
