"""Score labeled before-and-after fixtures. Extraction failures are counted apart from misses."""

from __future__ import annotations

import json
from pathlib import Path

from web_change_agent.extraction.extractor import extract_html
from web_change_agent.pipeline import compare_html
from web_change_agent.schemas.comparison import ComparisonReport


def evaluate_manifest(path: Path) -> dict[str, object]:
    document = json.loads(path.read_text(encoding="utf-8"))
    root = path.parent
    rows = []
    totals = {
        "substantive_recall": [0, 0],
        "substantive_precision": [0, 0],
        "evidence_accuracy": [0, 0],
        "noise_suppression": [0, 0],
        "classification_accuracy": [0, 0],
        "importance_agreement": [0, 0],
        "extraction_reliability": [0, 0],
    }
    for case in document["cases"]:
        previous_html = (root / case["previous"]).read_text(encoding="utf-8")
        current_html = (root / case["current"]).read_text(encoding="utf-8")
        report = compare_html(previous_html, current_html, page_name=case.get("name", "Page"))
        row = _score_case(case, report, previous_html, current_html)
        rows.append(row)
        for key, pair in row["counts"].items():
            totals[key][0] += pair[0]
            totals[key][1] += pair[1]
    return {"cases": rows, "totals": {key: _ratio(value[0], value[1]) for key, value in totals.items()}}


def format_evaluation(result: dict[str, object]) -> str:
    lines = ["Labeled comparison results", ""]
    totals = result["totals"]
    assert isinstance(totals, dict)
    for name, values in totals.items():
        assert isinstance(values, dict)
        lines.append(f"- {name}: {values['hit']}/{values['total']}")
    return "\n".join(lines)


def _score_case(
    case: dict,
    report: ComparisonReport,
    previous_html: str,
    current_html: str,
) -> dict[str, object]:
    expected = list(case.get("expected_substantive") or [])
    matched_expected: set[int] = set()
    matched_findings: set[int] = set()
    for index, item in enumerate(expected):
        for finding_index, finding in enumerate(report.substantive_changes):
            if finding_index in matched_findings:
                continue
            if _matches(item, finding):
                matched_expected.add(index)
                matched_findings.add(finding_index)
                break
    previous_text = extract_html(previous_html).normalized_text
    current_text = extract_html(current_html).normalized_text
    evidence_hit = 0
    evidence_total = 0
    for finding in report.substantive_changes:
        for item in finding.evidence:
            evidence_total += 1
            previous_ok = item.previous_text is None or item.previous_text in previous_text
            current_ok = item.current_text is None or item.current_text in current_text
            if previous_ok and current_ok:
                evidence_hit += 1
    reasons = {item.reason for item in report.ignored_changes}
    noise_expected = list(case.get("expected_ignored_reasons") or [])
    if case.get("expected_unreliable"):
        extraction = [1 if report.unreliable and not report.substantive_changes else 0, 1]
    else:
        extraction = [0 if report.unreliable else 1, 1]
    counts = {
        "substantive_recall": [len(matched_expected), len(expected)],
        "substantive_precision": [len(matched_findings), len(report.substantive_changes)]
        if case.get("closed")
        else [0, 0],
        "evidence_accuracy": [evidence_hit, evidence_total],
        "noise_suppression": [sum(1 for reason in noise_expected if reason in reasons), len(noise_expected)],
        "classification_accuracy": [len(matched_expected), len(expected)],
        "importance_agreement": [len(matched_expected), len(expected)],
        "extraction_reliability": extraction,
    }
    return {
        "name": case["name"],
        "counts": counts,
        "substantive": len(report.substantive_changes),
        "unreliable": report.unreliable,
    }


def _matches(expected: dict, finding) -> bool:
    if expected.get("category") and expected["category"] != finding.category:
        return False
    if expected.get("importance") and expected["importance"] != finding.importance.value:
        return False
    if expected.get("change_type") and expected["change_type"] != finding.change_type.value:
        return False
    section = expected.get("section")
    if section and section not in (finding.section or ""):
        return False
    if "percent" in expected:
        percents = [change.percent_change for change in finding.numeric_changes if change.percent_change is not None]
        if not any(abs(abs(value) - abs(float(expected["percent"]))) <= 0.2 for value in percents):
            return False
    text = expected.get("text")
    if text:
        blob = " ".join(f"{item.previous_text or ''} {item.current_text or ''}" for item in finding.evidence)
        if text not in blob:
            return False
    return True


def _ratio(hit: int, total: int) -> dict[str, int | float | None]:
    return {"hit": hit, "total": total, "ratio": None if total == 0 else hit / total}
