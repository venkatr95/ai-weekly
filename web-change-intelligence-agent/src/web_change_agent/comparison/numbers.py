"""Numeric differences are calculated here. Explanations may only repeat them."""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

from web_change_agent.schemas.change import NumericChange

_MONEY = re.compile(
    r"(?P<currency>€|\$|£|¥)\s*(?P<value>\d+(?:,\d{3})*(?:\.\d+)?)"
)
_MEASURE = re.compile(
    r"(?P<value>\d+(?:,\d{3})*(?:\.\d+)?)\s*(?P<unit>days?|projects?|requests?|users?|items?|hours?|months?|%)",
    re.IGNORECASE,
)
_VERSION = re.compile(r"\b(\d+\.\d+(?:\.\d+)?)\b")


def format_number(value: float) -> str:
    if value.is_integer():
        return str(int(value))
    rendered = f"{value:.4f}".rstrip("0").rstrip(".")
    return rendered or "0"


def format_percent(value: float) -> str:
    if abs(value - round(value)) < 1e-9:
        return f"{int(round(value))}%"
    return f"{value:.1f}%"


def percent_change(previous: Decimal, current: Decimal) -> Decimal | None:
    if previous == 0:
        return None
    return (current - previous) / abs(previous) * Decimal(100)


def _decimal(raw: str) -> Decimal | None:
    try:
        return Decimal(raw.replace(",", ""))
    except InvalidOperation:
        return None


def _direction(previous: Decimal, current: Decimal) -> str:
    if current > previous:
        return "increase"
    if current < previous:
        return "decrease"
    return "unchanged"


def _calculation(previous: Decimal, current: Decimal, unit: str, percent: Decimal | None) -> str:
    absolute = current - previous
    if percent is None:
        return (
            f"{current} - {previous} = {absolute} {unit}".strip()
            + "; a percentage was not calculated because the previous value is 0"
        )
    percent_text = format_percent(float(percent))
    return (
        f"({current} - {previous}) / abs({previous}) * 100 = {percent_text}"
    )


def extract_numeric_changes(previous: str, current: str) -> list[NumericChange]:
    changes: list[NumericChange] = []
    changes.extend(_pair_pattern(previous, current, _MONEY, "currency"))
    changes.extend(_pair_pattern(previous, current, _MEASURE, "unit"))
    changes.extend(_pair_versions(previous, current))
    return changes


def _pair_pattern(previous: str, current: str, pattern: re.Pattern[str], kind: str) -> list[NumericChange]:
    old_matches = list(pattern.finditer(previous))
    new_matches = list(pattern.finditer(current))
    paired: list[NumericChange] = []
    for old, new in zip(old_matches, new_matches):
        old_raw = old.group("value")
        new_raw = new.group("value")
        old_value = _decimal(old_raw)
        new_value = _decimal(new_raw)
        if old_value is None or new_value is None or old_value == new_value:
            continue
        if kind == "currency":
            unit = old.group("currency")
            previous_display = f"{unit}{old_raw}"
            current_display = f"{new.group('currency')}{new_raw}"
        else:
            unit = old.group("unit").lower()
            previous_display = f"{old_raw} {old.group('unit')}"
            current_display = f"{new_raw} {new.group('unit')}"
        percent = percent_change(old_value, new_value)
        paired.append(
            NumericChange(
                previous_raw=previous_display,
                current_raw=current_display,
                previous_value=float(old_value),
                current_value=float(new_value),
                unit=unit,
                direction=_direction(old_value, new_value),
                absolute_change=float(new_value - old_value),
                percent_change=None if percent is None else float(percent),
                calculation=_calculation(old_value, new_value, unit, percent),
            )
        )
    return paired


def _pair_versions(previous: str, current: str) -> list[NumericChange]:
    old_values = _VERSION.findall(previous)
    new_values = _VERSION.findall(current)
    paired: list[NumericChange] = []
    for old, new in zip(old_values, new_values):
        if old == new:
            continue
        paired.append(
            NumericChange(
                previous_raw=old,
                current_raw=new,
                previous_value=None,
                current_value=None,
                unit="version",
                direction="changed",
                absolute_change=None,
                percent_change=None,
                calculation=f"version changed from {old} to {new}; no percentage was calculated for a version string",
            )
        )
    return paired
