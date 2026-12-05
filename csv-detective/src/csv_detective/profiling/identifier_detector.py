"""Separate identifiers from measurements. A customer id is not a continuous variable."""

from __future__ import annotations

import re

import pandas as pd

_ID_NAME = re.compile(
    r"(^id$|_id$|^id_|uuid|guid|^sku$|_sku$|^code$|_code$|postal|zipcode|^zip$)",
    re.IGNORECASE,
)


def name_looks_like_identifier(name: str) -> bool:
    return _ID_NAME.search(name.strip()) is not None


def is_identifier(name: str, values: pd.Series, non_null_count: int) -> bool:
    if non_null_count == 0:
        return False
    if name_looks_like_identifier(name):
        return True
    unique_ratio = values.nunique(dropna=True) / non_null_count
    # A short column can be unique without being an identifier. Require a larger file.
    if non_null_count < 20 or unique_ratio < 0.98:
        return False
    numeric = pd.to_numeric(values, errors="coerce")
    if numeric.notna().mean() < 0.98:
        return False
    whole = numeric.dropna()
    return bool((whole % 1 == 0).all())
