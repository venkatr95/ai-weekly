"""When a page is due, and which findings are important enough to surface."""

from __future__ import annotations

from datetime import datetime, timedelta

from web_change_agent.schemas.change import IMPORTANCE_RANK, Importance

_LEVELS = {item.value for item in Importance}


def is_due(last_checked_at: str | None, interval_minutes: int, now: datetime) -> bool:
    if interval_minutes <= 0 or not last_checked_at:
        return True
    previous = datetime.fromisoformat(last_checked_at)
    if previous.tzinfo is None:
        previous = previous.replace(tzinfo=now.tzinfo)
    return now >= previous + timedelta(minutes=interval_minutes)


def meets_importance(level: str, minimum: str) -> bool:
    if minimum not in _LEVELS or level not in _LEVELS:
        return True
    return IMPORTANCE_RANK[Importance(level)] >= IMPORTANCE_RANK[Importance(minimum)]
