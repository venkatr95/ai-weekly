"""Compare missingness, numeric summaries, and category shares."""

from __future__ import annotations

from csv_detective.schemas.dataset import ColumnType, DatasetProfile


def distribution_changes(left: DatasetProfile, right: DatasetProfile) -> list[dict]:
    left_columns = {column.name: column for column in left.columns}
    changes: list[dict] = []
    for column in right.columns:
        other = left_columns.get(column.name)
        if other is None:
            continue
        missing_delta = column.null_percentage - other.null_percentage
        if abs(missing_delta) >= 0.1:
            changes.append(
                {
                    "kind": "missing_rate",
                    "column": column.name,
                    "left": other.null_percentage,
                    "right": column.null_percentage,
                    "absolute_change": missing_delta,
                }
            )
        if (
            column.inferred_type == ColumnType.numeric
            and other.inferred_type == ColumnType.numeric
            and column.statistics
            and other.statistics
            and (column.statistics.get("count") or 0) >= 5
            and (other.statistics.get("count") or 0) >= 5
        ):
            left_median = other.statistics.get("median")
            right_median = column.statistics.get("median")
            if left_median not in (None, 0) and right_median is not None:
                relative = (float(right_median) - float(left_median)) / abs(float(left_median))
                if abs(relative) >= 0.2:
                    changes.append(
                        {
                            "kind": "numeric_median",
                            "column": column.name,
                            "left_median": left_median,
                            "right_median": right_median,
                            "relative_change": relative,
                        }
                    )
        if column.top_values and other.top_values:
            distance = _share_distance(other.top_values, column.top_values, other.unique_count, column.unique_count)
            if distance >= 0.3:
                changes.append(
                    {
                        "kind": "category_frequency",
                        "column": column.name,
                        "total_variation": distance,
                    }
                )
    return changes


def _share_distance(left: dict[str, int], right: dict[str, int], left_unique: int, right_unique: int) -> float:
    left_total = sum(left.values()) or 1
    right_total = sum(right.values()) or 1
    labels = set(left) | set(right)
    distance = 0.0
    for label in labels:
        distance += abs((left.get(label, 0) / left_total) - (right.get(label, 0) / right_total))
    if left_unique != right_unique:
        distance += 0.0
    return distance / 2
