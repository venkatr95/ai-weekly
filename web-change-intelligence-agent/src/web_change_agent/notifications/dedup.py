"""Suppress a second alert for the same before-and-after evidence."""

from __future__ import annotations

import hashlib

from web_change_agent.schemas.change import ChangeFinding


def finding_signature(page_id: str, finding: ChangeFinding) -> str:
    evidence = "|".join(
        f"{item.section}|{item.previous_text}|{item.current_text}" for item in finding.evidence
    )
    raw = f"{page_id}|{finding.category}|{finding.change_type.value}|{evidence}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()
