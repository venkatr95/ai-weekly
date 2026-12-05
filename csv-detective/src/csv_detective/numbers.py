"""Conversions that keep calculated values in plain JSON types."""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd


def as_float(value: object) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    if math.isnan(number) or math.isinf(number):
        return None
    return number


def as_int(value: object) -> int | None:
    number = as_float(value)
    if number is None:
        return None
    if not number.is_integer():
        return None
    return int(number)


def plain(value: Any) -> Any:
    """Return a JSON-ready copy of a calculated value."""

    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return None
        return value
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        return as_float(value)
    if isinstance(value, (pd.Timestamp,)):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(key): plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [plain(item) for item in value]
    number = as_float(value)
    if number is not None:
        return number
    return str(value)
