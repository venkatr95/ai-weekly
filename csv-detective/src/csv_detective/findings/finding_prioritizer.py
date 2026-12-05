"""Rank findings with a fixed score. The language model cannot change this order."""

from __future__ import annotations

from csv_detective.config import AnalysisSettings
from csv_detective.numbers import as_float
from csv_detective.schemas.finding import Finding, Severity

_WEIGHT = {
    Severity.critical: 100,
    Severity.high: 70,
    Severity.medium: 40,
    Severity.low: 15,
    Severity.informational: 5,
}


def prioritize(findings: list[Finding], settings: AnalysisSettings) -> list[Finding]:
    scored = sorted(findings, key=lambda item: _score(item, settings), reverse=True)
    ranked: list[Finding] = []
    for index, finding in enumerate(scored, start=1):
        ranked.append(finding.model_copy(update={"rank": index}))
    return ranked


def _score(finding: Finding, settings: AnalysisSettings) -> float:
    score = float(_WEIGHT[finding.severity])
    score += min(len(finding.affected_rows), 50)
    if settings.target_column and settings.target_column in finding.affected_columns:
        score += 20
    magnitude = as_float(finding.calculated_values.get("deviation_ratio"))
    if magnitude is not None:
        score += min(magnitude, 25)
    coefficient = as_float(finding.calculated_values.get("coefficient"))
    if coefficient is not None:
        score += abs(coefficient) * 10
    return score
