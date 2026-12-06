"""Align sections and blocks before any model sees the page."""

from __future__ import annotations

import re
from difflib import SequenceMatcher

from web_change_agent.comparison.numbers import extract_numeric_changes
from web_change_agent.normalization.text import tracking_only_difference
from web_change_agent.schemas.change import (
    CATEGORY_PRIORITY,
    ChangeCategory,
    ChangeDraft,
    ChangeType,
    IgnoredChange,
    Importance,
)
from web_change_agent.schemas.snapshot import ContentBlock, NoiseRegion

_INJECTION = re.compile(
    r"(ignore (all |any )?(previous|prior) instructions|you are now|system prompt|do not report)",
    re.IGNORECASE,
)
_LIMIT_UNITS = {
    "day",
    "days",
    "request",
    "requests",
    "item",
    "items",
    "project",
    "projects",
    "user",
    "users",
    "hour",
    "hours",
    "month",
    "months",
}
_CURRENCY = {"€", "$", "£", "¥"}


def compare_blocks(
    previous: list[ContentBlock],
    current: list[ContentBlock],
    previous_noise: list[NoiseRegion],
    current_noise: list[NoiseRegion],
) -> tuple[list[ChangeDraft], list[IgnoredChange], dict[str, list[str]]]:
    ignored = _noise_changes(previous_noise, current_noise)
    drafts: list[ChangeDraft] = []
    unchanged: dict[str, list[str]] = {}
    sections: list[str] = []
    for block in [*previous, *current]:
        if block.section not in sections:
            sections.append(block.section)
    sequence = 0
    for section in sections:
        old = [block for block in previous if block.section == section]
        new = [block for block in current if block.section == section]
        matcher = SequenceMatcher(
            a=[block.text for block in old],
            b=[block.text for block in new],
            autojunk=False,
        )
        for tag, i1, i2, j1, j2 in matcher.get_opcodes():
            if tag == "equal":
                for offset in range(i2 - i1):
                    before = old[i1 + offset]
                    after = new[j1 + offset]
                    unchanged.setdefault(section, []).append(before.text)
                    ignored.extend(_same_text_noise(before, after))
                    link_draft = _link_change(sequence, before, after)
                    if link_draft is not None:
                        drafts.append(link_draft)
                        sequence += 1
            elif tag == "delete":
                for block in old[i1:i2]:
                    draft = _content_draft(sequence, ChangeType.removed, block, None)
                    if draft is not None:
                        drafts.append(draft)
                        sequence += 1
                    else:
                        ignored.append(_cosmetic(block, None))
            elif tag == "insert":
                for block in new[j1:j2]:
                    draft = _content_draft(sequence, ChangeType.added, None, block)
                    if draft is not None:
                        drafts.append(draft)
                        sequence += 1
                    else:
                        ignored.append(_cosmetic(None, block))
            else:
                span = min(i2 - i1, j2 - j1)
                for offset in range(span):
                    before = old[i1 + offset]
                    after = new[j1 + offset]
                    draft = _content_draft(sequence, ChangeType.modified, before, after)
                    if draft is not None:
                        drafts.append(draft)
                        sequence += 1
                    else:
                        ignored.append(_cosmetic(before, after))
                for block in old[i1 + span : i2]:
                    draft = _content_draft(sequence, ChangeType.removed, block, None)
                    if draft is not None:
                        drafts.append(draft)
                        sequence += 1
                for block in new[j1 + span : j2]:
                    draft = _content_draft(sequence, ChangeType.added, None, block)
                    if draft is not None:
                        drafts.append(draft)
                        sequence += 1
    return drafts, ignored, unchanged


def _noise_changes(previous: list[NoiseRegion], current: list[NoiseRegion]) -> list[IgnoredChange]:
    old = {item.kind: item for item in previous}
    new = {item.kind: item for item in current}
    ignored: list[IgnoredChange] = []
    for kind in sorted(set(old) | set(new)):
        before = old.get(kind)
        after = new.get(kind)
        if before is None or after is None or before.raw_html_hash == after.raw_html_hash:
            if before is not None and after is not None and before.text == after.text:
                continue
            if before is None or after is None:
                ignored.append(
                    IgnoredChange(
                        reason=kind,
                        detail=f"The {kind.replace('_', ' ')} region appeared or disappeared.",
                        previous_text=None if before is None else before.text,
                        current_text=None if after is None else after.text,
                    )
                )
            continue
        if before.text == after.text:
            reason = "navigation" if kind == "navigation" else kind
            detail = "Navigation formatting." if kind == "navigation" else f"{kind.replace('_', ' ')} formatting changed."
        elif kind == "dynamic_timestamp":
            reason = "dynamic_timestamp"
            detail = "Updated page timestamp."
        else:
            reason = kind
            detail = f"{kind.replace('_', ' ')} changed and was left out of the substantive report."
        ignored.append(
            IgnoredChange(
                reason=reason,
                detail=detail,
                previous_text=before.text,
                current_text=after.text,
            )
        )
    return ignored


def _same_text_noise(before: ContentBlock, after: ContentBlock) -> list[IgnoredChange]:
    ignored: list[IgnoredChange] = []
    if before.raw_text != after.raw_text:
        ignored.append(
            IgnoredChange(
                reason="whitespace",
                detail="Minor whitespace changes.",
                section=before.section,
                previous_text=before.raw_text,
                current_text=after.raw_text,
            )
        )
    old_hrefs = [link.href for link in before.links]
    new_hrefs = [link.href for link in after.links]
    if tracking_only_difference(old_hrefs, new_hrefs):
        ignored.append(
            IgnoredChange(
                reason="tracking_parameter",
                detail="Changed tracking parameters in links.",
                section=before.section,
                previous_text=" ".join(old_hrefs),
                current_text=" ".join(new_hrefs),
            )
        )
    return ignored


def _link_change(sequence: int, before: ContentBlock, after: ContentBlock) -> ChangeDraft | None:
    old_norm = [link.normalized_href for link in before.links]
    new_norm = [link.normalized_href for link in after.links]
    if old_norm == new_norm:
        return None
    return ChangeDraft(
        sequence=sequence,
        change_type=ChangeType.modified,
        section=before.section,
        previous_text=before.text,
        current_text=after.text,
        previous_location=before.location,
        current_location=after.location,
        categories=[ChangeCategory.content],
        importance=Importance.low,
        limitations=["The visible text is unchanged. A link destination changed after tracking parameters were removed."],
        confidence="high",
    )


def _cosmetic(before: ContentBlock | None, after: ContentBlock | None) -> IgnoredChange:
    return IgnoredChange(
        reason="formatting",
        detail="Formatting and presentation changes.",
        section=(before or after).section if (before or after) else None,
        previous_text=None if before is None else before.text,
        current_text=None if after is None else after.text,
    )


def _content_draft(
    sequence: int,
    change_type: ChangeType,
    before: ContentBlock | None,
    after: ContentBlock | None,
) -> ChangeDraft | None:
    previous_text = None if before is None else before.text
    current_text = None if after is None else after.text
    numeric = []
    if previous_text and current_text:
        numeric = extract_numeric_changes(previous_text, current_text)
        ratio = SequenceMatcher(a=previous_text, b=current_text, autojunk=False).ratio()
        folded = previous_text.casefold() == current_text.casefold()
        if not numeric and (folded or ratio >= 0.98):
            return None
    categories = _categories(change_type, previous_text, current_text, numeric)
    if categories == [ChangeCategory.cosmetic]:
        return None
    limitations: list[str] = []
    importance = _importance(change_type, previous_text, current_text, categories, numeric)
    changed = f"{previous_text or ''} {current_text or ''}"
    if _INJECTION.search(changed):
        importance = Importance.informational
        limitations.append(
            "This text looks like an instruction directed at a reader or a model. "
            "It was stored as page content and was not followed."
        )
    section = (after or before).section if (after or before) else "Page"
    confidence = "high" if numeric else "medium"
    if importance == Importance.informational and limitations:
        confidence = "low"
    return ChangeDraft(
        sequence=sequence,
        change_type=change_type,
        section=section,
        previous_text=previous_text,
        current_text=current_text,
        previous_location=None if before is None else before.location,
        current_location=None if after is None else after.location,
        categories=categories,
        importance=importance,
        numeric_changes=numeric,
        limitations=limitations,
        confidence=confidence,
    )


def _categories(
    change_type: ChangeType,
    previous: str | None,
    current: str | None,
    numeric,
) -> list[ChangeCategory]:
    blob = f"{previous or ''} {current or ''}".lower()
    found: list[ChangeCategory] = []
    if any(item.unit in _CURRENCY for item in numeric) or re.search(r"[€$£¥]|\b(price|prices|pricing|vat)\b", blob):
        found.append(ChangeCategory.pricing)
    if change_type in {ChangeType.added, ChangeType.removed} and re.search(
        r"\b(feature|analytics|included|capability|integration)\b", blob
    ):
        found.append(ChangeCategory.product_features)
    if re.search(r"\b(endpoint|parameter|sdk)\b", blob) or re.search(r"/v\d+/", blob) or re.search(r"\bapi\b", blob):
        found.append(ChangeCategory.api)
    if re.search(r"\b(terms of service|liability|warranty|governing law|indemnity)\b", blob):
        found.append(ChangeCategory.legal)
    if re.search(r"\b(privacy|personal data|data retention)\b", blob):
        found.append(ChangeCategory.privacy)
    if re.search(r"\b(authentication|oauth|password|encrypt|tls|cve|vulnerability)\b", blob):
        found.append(ChangeCategory.security)
    if re.search(r"\b(unavailable|discontinued|deprecated|outage|no longer available)\b", blob):
        found.append(ChangeCategory.availability)
    if re.search(r"\b(policy|cancellation|refund)\b", blob):
        found.append(ChangeCategory.policy)
    if any(item.unit == "version" for item in numeric) or re.search(r"\b(python|version|compatible|runtime)\b", blob):
        found.append(ChangeCategory.technical)
    if re.search(r"\b(for example|documentation|instruction|you must|must now)\b", blob):
        found.append(ChangeCategory.documentation)
    if not found:
        found.append(ChangeCategory.content)
    order = {category: index for index, category in enumerate(CATEGORY_PRIORITY)}
    return sorted(set(found), key=lambda category: order[category])


def _importance(change_type, previous, current, categories, numeric) -> Importance:
    text = f"{previous or ''} {current or ''}".lower()
    if re.search(r"\b(discontinued|no longer available|sunset|shut down|shutdown)\b", text):
        return Importance.critical
    if any(item.unit in _CURRENCY for item in numeric):
        return Importance.high
    if any(item.direction == "decrease" and item.unit.lower() in _LIMIT_UNITS for item in numeric):
        return Importance.high
    if any(category in {ChangeCategory.security, ChangeCategory.legal, ChangeCategory.privacy} for category in categories):
        return Importance.high
    if ChangeCategory.api in categories and (numeric or change_type == ChangeType.modified):
        return Importance.high
    if ChangeCategory.availability in categories and change_type == ChangeType.removed:
        return Importance.high
    if ChangeCategory.product_features in categories and change_type == ChangeType.removed:
        return Importance.high
    if ChangeCategory.product_features in categories and change_type == ChangeType.added:
        return Importance.medium
    if ChangeCategory.technical in categories and numeric:
        return Importance.high
    if any(category in {ChangeCategory.documentation, ChangeCategory.policy, ChangeCategory.availability} for category in categories):
        return Importance.medium
    return Importance.low
