"""Row numbers stay tied to the original CSV line, not a filtered DataFrame index."""

from __future__ import annotations

import pandas as pd

from csv_detective.config import LINE


def rows_where(frame: pd.DataFrame, mask: pd.Series) -> list[int]:
    selected = frame.loc[mask.fillna(False), LINE]
    return sorted({int(value) for value in selected.tolist()})


def slug(*parts: str) -> str:
    text = "-".join(part.strip().casefold().replace(" ", "_") for part in parts if part)
    cleaned = "".join(character if character.isalnum() or character in {"-", "_"} else "-" for character in text)
    while "--" in cleaned:
        cleaned = cleaned.replace("--", "-")
    return cleaned.strip("-") or "finding"
