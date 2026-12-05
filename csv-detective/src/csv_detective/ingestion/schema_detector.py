"""Keep original column names and make duplicate names addressable."""

from __future__ import annotations


def unique_column_names(headers: list[str]) -> tuple[list[str], list[str]]:
    warnings: list[str] = []
    seen: dict[str, int] = {}
    names: list[str] = []
    for index, raw in enumerate(headers, start=1):
        name = raw.strip()
        if not name:
            name = f"column_{index}"
            warnings.append(f"Column {index} had a blank header and was named {name}.")
        count = seen.get(name, 0) + 1
        seen[name] = count
        if count == 1:
            names.append(name)
            continue
        renamed = f"{name}__{count}"
        warnings.append(f"Duplicate column name {name!r} was renamed to {renamed!r}. The original header text is unchanged in the file.")
        names.append(renamed)
    return names, warnings
