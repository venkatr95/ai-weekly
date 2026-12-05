"""Score a labeled manifest. Outlier labels are expectations, not proof that a row is wrong."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from csv_detective.ai.explanation_generator import faithful
from csv_detective.config import AnalysisSettings
from csv_detective.pipeline import analyze_file
from csv_detective.schemas.finding import FindingCategory
from csv_detective.schemas.report import AnalysisReport


@dataclass
class Metric:
    name: str
    matched: int = 0
    total: int = 0

    @property
    def rate(self) -> float | None:
        if self.total == 0:
            return None
        return self.matched / self.total


@dataclass
class EvaluationRun:
    metrics: dict[str, Metric] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)

    def add(self, name: str, matched: int, total: int) -> None:
        metric = self.metrics.setdefault(name, Metric(name))
        metric.matched += matched
        metric.total += total


def evaluate_manifest(path: Path, settings: AnalysisSettings | None = None) -> EvaluationRun:
    manifest = json.loads(path.read_text(encoding="utf-8"))
    root = path.parent
    run = EvaluationRun()
    chosen = settings or AnalysisSettings(no_llm=True)
    for spec in manifest["datasets"]:
        csv_path = (root / spec["path"]).resolve()
        report = analyze_file(csv_path, chosen, store=None)
        again = analyze_file(csv_path, chosen, store=None)
        _score_dataset(spec["id"], spec, report, again, run)
    return run


def format_evaluation(run: EvaluationRun) -> str:
    lines = ["CSV Detective evaluation", ""]
    for name in (
        "quality_recall",
        "quality_precision",
        "outlier_recall",
        "outlier_precision",
        "numerical_accuracy",
        "trend_accuracy",
        "relationship_recall",
        "explanation_faithfulness",
        "reproducibility",
        "question_usefulness",
    ):
        metric = run.metrics.get(name)
        if metric is None or metric.rate is None:
            lines.append(f"{name}: not labeled")
        else:
            lines.append(f"{name}: {metric.matched}/{metric.total} ({metric.rate:.0%})")
    lines.extend(run.notes)
    return "\n".join(lines)


def _score_dataset(dataset: str, spec: dict, report: AnalysisReport, again: AnalysisReport, run: EvaluationRun) -> None:
    for check in spec.get("numeric_checks", []):
        actual = _statistic(report, check["column"], check["statistic"])
        expected = float(check["value"])
        matched = actual is not None and abs(actual - expected) <= 1e-6 * max(1.0, abs(expected))
        run.add("numerical_accuracy", int(matched), 1)
        if not matched:
            run.notes.append(f"{dataset}: {check['column']} {check['statistic']} was {actual}, expected {expected}.")
    for label in spec.get("expected_outliers", []):
        flagged = _outlier_rows(report, label["column"])
        expected_rows = set(label["rows"])
        hits = expected_rows & flagged
        run.add("outlier_recall", len(hits), len(expected_rows))
        if label.get("closed"):
            run.add("outlier_precision", len(flagged & expected_rows), len(flagged))
    expected_issues = spec.get("expected_issues", [])
    for label in expected_issues:
        matched = _has_issue(report, label["method"], label.get("column"))
        run.add("quality_recall", int(matched), 1)
        if not matched:
            run.notes.append(f"{dataset}: missing issue {label['method']} on {label.get('column')}.")
    if spec.get("expected_issues_closed"):
        quality = [finding for finding in report.findings if finding.category == FindingCategory.quality]
        methods = {item["method"] for item in expected_issues}
        genuine = [
            finding
            for finding in quality
            if finding.method in methods
            and any(not item.get("column") or item["column"] in finding.affected_columns for item in expected_issues if item["method"] == finding.method)
        ]
        run.add("quality_precision", len(genuine), len(quality))
    for label in spec.get("expected_relationships", []):
        matched = any(
            set(label["columns"]).issubset(set(finding.affected_columns)) and finding.method == label.get("method", finding.method)
            for finding in report.findings
            if finding.category == FindingCategory.relationship
        )
        run.add("relationship_recall", int(matched), 1)
    if "expected_trend" in spec:
        matched = any(finding.method == spec["expected_trend"] for finding in report.findings)
        run.add("trend_accuracy", int(matched), 1)
        if not matched:
            run.notes.append(f"{dataset}: trend method {spec['expected_trend']} was not found.")
    checked = [finding for finding in report.findings if finding.explanation]
    faithful_count = sum(1 for finding in checked if faithful(finding.explanation or "", finding))
    if checked:
        run.add("explanation_faithfulness", faithful_count, len(checked))
    run.add("reproducibility", int(_signature(report) == _signature(again)), 1)
    if report.suggested_questions:
        known = {finding.finding_id for finding in report.findings}
        columns = {column.name for column in report.dataset_profile.columns}
        useful = sum(
            1
            for question in report.suggested_questions
            if set(question.related_findings).issubset(known) and set(question.required_columns).issubset(columns)
        )
        run.add("question_usefulness", useful, len(report.suggested_questions))


def _statistic(report: AnalysisReport, column: str, name: str) -> float | None:
    for profile in report.dataset_profile.columns:
        if profile.name == column and profile.statistics and name in profile.statistics:
            value = profile.statistics[name]
            return None if value is None else float(value)
    return None


def _outlier_rows(report: AnalysisReport, column: str) -> set[int]:
    rows: set[int] = set()
    for finding in report.findings:
        if finding.category != FindingCategory.outlier or finding.method in {"method_disagreement", "iqr", "zscore", "modified_zscore"} and False:
            continue
        if finding.category == FindingCategory.outlier and column in finding.affected_columns and finding.affected_rows and finding.method != "method_disagreement":
            if "skipped" in finding.finding_id:
                continue
            rows.update(finding.affected_rows)
    return rows


def _has_issue(report: AnalysisReport, method: str, column: str | None) -> bool:
    for finding in report.findings:
        if finding.method != method:
            continue
        if column and column not in finding.affected_columns:
            continue
        return True
    return False


def _signature(report: AnalysisReport) -> list[tuple]:
    return [
        (
            finding.finding_id,
            finding.method,
            tuple(finding.affected_rows),
            json.dumps(finding.calculated_values, sort_keys=True, default=str),
        )
        for finding in report.findings
    ]
