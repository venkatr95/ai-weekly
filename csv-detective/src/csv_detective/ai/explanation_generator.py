"""Fill explanations from findings. A model sentence that adds a number is discarded."""

from __future__ import annotations

import re
from typing import Any

from csv_detective.ai.provider import complete
from csv_detective.config import AnalysisSettings
from csv_detective.errors import ProviderError
from csv_detective.schemas.finding import Finding

_NUMBER = re.compile(r"(?<![\w.])[-+]?\d+(?:\.\d+)?")


def apply_explanations(findings: list[Finding], settings: AnalysisSettings, transport=None) -> tuple[list[Finding], list[str]]:
    prepared = [item if item.explanation else item.model_copy(update={"explanation": item.description}) for item in findings]
    notes: list[str] = []
    if settings.resolved_provider() != "xai":
        return prepared, notes
    try:
        payload = complete(settings, prepared, transport)
    except ProviderError as exc:
        notes.append(f"The model explanation was not used: {exc}")
        return prepared, notes
    by_id = {item.finding_id: item for item in prepared}
    raw = payload.get("explanations")
    if not isinstance(raw, list):
        notes.append("The model explanation was not used: the response had no explanations array.")
        return prepared, notes
    for item in raw:
        if not isinstance(item, dict):
            continue
        finding = by_id.get(item.get("finding_id"))
        text = item.get("explanation")
        if finding is None or not isinstance(text, str) or not text.strip():
            continue
        if not faithful(text, finding):
            notes.append(f"The model explanation for {finding.finding_id} was discarded because it introduced a number that was not calculated.")
            continue
        by_id[finding.finding_id] = finding.model_copy(update={"explanation": text.strip()})
    ordered = [by_id[item.finding_id] for item in prepared]
    return ordered, notes


def faithful(text: str, finding: Finding) -> bool:
    allowed = _allowed_numbers(finding)
    for match in _NUMBER.findall(text):
        if not _close(float(match), allowed):
            return False
    return True


def _allowed_numbers(finding: Finding) -> list[float]:
    numbers: list[float] = []
    _walk(finding.calculated_values, numbers)
    _walk(finding.parameters, numbers)
    _walk(finding.affected_rows, numbers)
    _walk(finding.sample_size, numbers)
    _walk(finding.description, numbers)
    return numbers


def _walk(value: Any, numbers: list[float]) -> None:
    if isinstance(value, bool) or value is None:
        return
    if isinstance(value, (int, float)):
        numbers.append(float(value))
        return
    if isinstance(value, str):
        for match in _NUMBER.findall(value):
            numbers.append(float(match))
        return
    if isinstance(value, dict):
        for item in value.values():
            _walk(item, numbers)
        return
    if isinstance(value, (list, tuple)):
        for item in value:
            _walk(item, numbers)


def _close(number: float, allowed: list[float]) -> bool:
    for item in allowed:
        scale = max(1.0, abs(item), abs(number))
        if abs(item - number) <= 0.002 * scale:
            return True
        if abs((item * 100) - number) <= 0.11:
            return True
    return False
