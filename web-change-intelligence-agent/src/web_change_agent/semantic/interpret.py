"""Group aligned edits and explain them from calculated values."""

from __future__ import annotations

import re

from web_change_agent.comparison.numbers import format_percent
from web_change_agent.schemas.change import (
    CATEGORY_LABELS,
    CATEGORY_PRIORITY,
    IMPORTANCE_RANK,
    ChangeCategory,
    ChangeDraft,
    ChangeEvidence,
    ChangeFinding,
    ChangeType,
    Importance,
    NumericChange,
)

_CURRENCY = {"€", "$", "£", "¥"}


def build_findings(
    drafts: list[ChangeDraft],
    *,
    previous_snapshot_id: str,
    current_snapshot_id: str,
    unchanged_lines: dict[str, list[str]],
) -> list[ChangeFinding]:
    grouped: dict[tuple[str, ChangeCategory], list[ChangeDraft]] = {}
    order: list[tuple[str, ChangeCategory]] = []
    for draft in drafts:
        key = (draft.section, draft.categories[0])
        if key not in grouped:
            grouped[key] = []
            order.append(key)
        grouped[key].append(draft)
    findings = [_one_finding(grouped[key], previous_snapshot_id, current_snapshot_id, unchanged_lines) for key in order]
    findings.sort(key=lambda finding: (-IMPORTANCE_RANK[finding.importance], _sequence(finding, grouped)))
    for index, finding in enumerate(findings, start=1):
        finding.finding_id = f"f{index}"
    return findings


def _sequence(finding: ChangeFinding, grouped: dict[tuple[str, ChangeCategory], list[ChangeDraft]]) -> int:
    key = (finding.section or "", ChangeCategory(finding.category))
    items = grouped.get(key) or []
    if not items:
        return 0
    return min(item.sequence for item in items)


def _one_finding(
    items: list[ChangeDraft],
    previous_snapshot_id: str,
    current_snapshot_id: str,
    unchanged_lines: dict[str, list[str]],
) -> ChangeFinding:
    categories: list[ChangeCategory] = []
    for item in items:
        for category in item.categories:
            if category not in categories:
                categories.append(category)
    order = {category: index for index, category in enumerate(CATEGORY_PRIORITY)}
    categories.sort(key=lambda category: order[category])
    primary = categories[0]
    importance = max(items, key=lambda item: IMPORTANCE_RANK[item.importance]).importance
    change_type = _group_type(items)
    numeric = _dedupe_numeric([change for item in items for change in item.numeric_changes])
    limitations: list[str] = []
    for item in items:
        for note in item.limitations:
            if note not in limitations:
                limitations.append(note)
    section = items[0].section
    summary, explanation, impact = _explain(items, primary, change_type, numeric, unchanged_lines.get(section, []))
    if primary == ChangeCategory.product_features and change_type == ChangeType.added:
        note = "The page does not clarify whether this feature was newly introduced or simply newly documented."
        if note not in limitations:
            limitations.append(note)
    evidence = [
        ChangeEvidence(
            previous_snapshot_id=previous_snapshot_id,
            current_snapshot_id=current_snapshot_id,
            section=item.section,
            previous_text=item.previous_text,
            current_text=item.current_text,
            previous_location=item.previous_location,
            current_location=item.current_location,
        )
        for item in items
    ]
    confidence = "high" if numeric else items[0].confidence
    if importance == Importance.informational:
        confidence = "low"
    return ChangeFinding(
        finding_id="pending",
        categories=categories,
        category=primary.value,
        importance=importance,
        change_type=change_type,
        summary=summary,
        explanation=explanation,
        evidence=evidence,
        potential_impact=impact,
        confidence=confidence,
        limitations=limitations,
        numeric_changes=numeric,
        section=section,
    )


def _group_type(items: list[ChangeDraft]) -> ChangeType:
    kinds = {item.change_type for item in items}
    if len(kinds) == 1:
        return kinds.pop()
    return ChangeType.modified


def _dedupe_numeric(changes: list[NumericChange]) -> list[NumericChange]:
    seen: set[tuple[str, str, str]] = set()
    unique: list[NumericChange] = []
    for change in changes:
        key = (change.previous_raw, change.current_raw, change.unit)
        if key in seen:
            continue
        seen.add(key)
        unique.append(change)
    return unique


def _section_label(section: str) -> str:
    return re.sub(r"\s+plan$", "", section.strip(), flags=re.IGNORECASE).strip() or section


def _explain(
    items: list[ChangeDraft],
    primary: ChangeCategory,
    change_type: ChangeType,
    numeric: list[NumericChange],
    unchanged: list[str],
) -> tuple[str, str, str | None]:
    section = items[0].section
    label = _section_label(section)
    prices = [item for item in numeric if item.unit in _CURRENCY]
    if prices:
        return _price_explanation(section, label, prices, unchanged)
    if primary == ChangeCategory.product_features and change_type == ChangeType.added:
        text = next(item.current_text for item in items if item.current_text)
        summary = f"New {label} feature"
        explanation = (
            f"The {section} now lists \"{text}\". "
            "The page does not clarify whether this feature was newly introduced or simply newly documented."
        )
        return summary, explanation, "The listed plan contents changed."
    if change_type == ChangeType.removed:
        text = next(item.previous_text for item in items if item.previous_text)
        return (
            f"Removed {label} content",
            f"The {section} no longer lists \"{text}\".",
            "A previously listed statement is absent from the later snapshot.",
        )
    if change_type == ChangeType.added:
        text = next(item.current_text for item in items if item.current_text)
        return (
            f"Added {label} content",
            f"The {section} now includes \"{text}\".",
            None,
        )
    parts = []
    for change in numeric:
        if change.unit == "version":
            parts.append(f"The version text changed from {change.previous_raw} to {change.current_raw}.")
        elif change.percent_change is None:
            parts.append(
                f"The value changed from {change.previous_raw} to {change.current_raw}. "
                "A percentage was not calculated because the previous value is 0."
            )
        else:
            parts.append(
                f"The value changed from {change.previous_raw} to {change.current_raw}, "
                f"a {format_percent(abs(change.percent_change))} {change.direction}. "
                f"Calculation: {change.calculation}."
            )
    previous = next((item.previous_text for item in items if item.previous_text), None)
    current = next((item.current_text for item in items if item.current_text), None)
    if not parts and previous and current:
        parts.append(f"The wording in {section} changed.")
    summary = f"{label} {CATEGORY_LABELS[primary].lower()} changed"
    if primary == ChangeCategory.availability and any(
        "discontinued" in (item.current_text or "").lower() for item in items
    ):
        summary = f"{label} availability changed"
    explanation = " ".join(parts)
    if previous and current:
        explanation += f" Previous text: \"{previous}\". Current text: \"{current}\"."
    impact = "The later snapshot states a different requirement or description."
    return summary, explanation.strip(), impact


def _price_explanation(
    section: str,
    label: str,
    prices: list[NumericChange],
    unchanged: list[str],
) -> tuple[str, str, str]:
    first = prices[0]
    direction = first.direction
    if label.lower() == "pricing":
        summary = f"Pricing {direction}d" if direction in {"increase", "decrease"} else "Pricing changed"
    else:
        verb = f"{direction}d" if direction in {"increase", "decrease"} else "changed"
        summary = f"{label} pricing {verb}"
    sentences = []
    for change in prices:
        if change.percent_change is None:
            sentences.append(
                f"The {section} price changed from {change.previous_raw} to {change.current_raw}. "
                "A percentage was not calculated because the previous value is 0."
            )
        else:
            sentences.append(
                f"The {section} price {change.direction}d from {change.previous_raw} to {change.current_raw}, "
                f"a {format_percent(abs(change.percent_change))} {change.direction}. "
                f"Calculation: {change.calculation}."
            )
    if any("project" in line.lower() for line in unchanged) and any("support" in line.lower() for line in unchanged):
        sentences.append("The listed project limit and support offering remain unchanged.")
    elif unchanged:
        sentences.append("Other listed details in this section remain unchanged.")
    return summary, " ".join(sentences), "The listed price is different, which can change what a buyer pays."
