"""Drop findings whose excerpts or arithmetic are not in the snapshots."""

from __future__ import annotations

import re

from web_change_agent.comparison.numbers import percent_change
from web_change_agent.schemas.change import ChangeFinding
from decimal import Decimal

_NUMBER = re.compile(r"(?<![\w.])[-+]?\d+(?:\.\d+)?")
_DIRECTION_WORDS = {
    "increase": ("increase", "increased", "higher"),
    "decrease": ("decrease", "decreased", "lower"),
}


def evidence_problems(finding: ChangeFinding, previous_text: str, current_text: str) -> list[str]:
    problems: list[str] = []
    for item in finding.evidence:
        if item.previous_text and item.previous_text not in previous_text:
            problems.append("A previous excerpt is not in the previous snapshot.")
        if item.current_text and item.current_text not in current_text:
            problems.append("A current excerpt is not in the current snapshot.")
        if finding.change_type.value == "added" and item.previous_text:
            problems.append("An addition cites previous text.")
        if finding.change_type.value == "removed" and item.current_text:
            problems.append("A removal cites current text.")
    for change in finding.numeric_changes:
        if change.previous_value is None or change.current_value is None:
            continue
        expected = percent_change(Decimal(str(change.previous_value)), Decimal(str(change.current_value)))
        if expected is None and change.percent_change is not None:
            problems.append("A percentage was stored even though the previous value is 0.")
        if expected is not None and change.percent_change is not None:
            if abs(float(expected) - change.percent_change) > 0.05:
                problems.append("A stored percentage does not match the extracted values.")
        if change.direction == "increase" and change.current_value < change.previous_value:
            problems.append("The change direction does not match the values.")
        if change.direction == "decrease" and change.current_value > change.previous_value:
            problems.append("The change direction does not match the values.")
    return problems


def explanation_is_faithful(explanation: str, finding: ChangeFinding) -> bool:
    allowed: list[float] = []
    for change in finding.numeric_changes:
        if change.previous_value is not None:
            allowed.append(change.previous_value)
        if change.current_value is not None:
            allowed.append(change.current_value)
        if change.absolute_change is not None:
            allowed.append(change.absolute_change)
            allowed.append(abs(change.absolute_change))
        if change.percent_change is not None:
            allowed.append(change.percent_change)
            allowed.append(abs(change.percent_change))
        for raw in (change.previous_raw, change.current_raw):
            allowed.extend(_numbers(raw))
    for item in finding.evidence:
        allowed.extend(_numbers(item.previous_text or ""))
        allowed.extend(_numbers(item.current_text or ""))
    for token in _numbers(explanation):
        if not any(abs(token - candidate) <= 0.05 or abs(token - candidate * 100) <= 0.05 for candidate in allowed):
            return False
    directions = {change.direction for change in finding.numeric_changes if change.direction in _DIRECTION_WORDS}
    if len(directions) == 1:
        direction = directions.pop()
        other = "decrease" if direction == "increase" else "increase"
        lowered = explanation.lower()
        if any(word in lowered for word in _DIRECTION_WORDS[other]) and not any(
            word in lowered for word in _DIRECTION_WORDS[direction]
        ):
            return False
    return True


def _numbers(text: str) -> list[float]:
    values: list[float] = []
    for match in _NUMBER.findall(text):
        try:
            values.append(float(match))
        except ValueError:
            continue
    return values
