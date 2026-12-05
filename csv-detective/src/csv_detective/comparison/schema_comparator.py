"""Column presence and inferred-type differences."""

from __future__ import annotations

from csv_detective.schemas.dataset import DatasetProfile


def schema_changes(left: DatasetProfile, right: DatasetProfile) -> dict[str, list]:
    left_types = {column.name: column.inferred_type.value for column in left.columns}
    right_types = {column.name: column.inferred_type.value for column in right.columns}
    added = sorted(set(right_types) - set(left_types))
    removed = sorted(set(left_types) - set(right_types))
    changed = [
        {"column": name, "left_type": left_types[name], "right_type": right_types[name]}
        for name in sorted(set(left_types) & set(right_types))
        if left_types[name] != right_types[name]
    ]
    return {"added_columns": added, "removed_columns": removed, "type_changes": changed}
