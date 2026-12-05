"""Build the dataset overview from a loaded table."""

from __future__ import annotations

import pandas as pd

from csv_detective.config import LINE, AnalysisSettings
from csv_detective.ingestion.csv_loader import LoadedTable, rejection_counts, user_columns
from csv_detective.profiling.column_profiler import profile_column
from csv_detective.schemas.dataset import DatasetProfile


def profile_dataset(loaded: LoadedTable, settings: AnalysisSettings) -> DatasetProfile:
    frame = loaded.frame
    columns = user_columns(frame)
    data = frame[columns] if columns else frame.drop(columns=[LINE], errors="ignore")
    profiles = [profile_column(data[name], name, settings) for name in columns] if columns else []
    row_count = int(len(frame))
    missing_cells = int(data.isna().sum().sum()) if row_count and columns else 0
    cells = row_count * len(columns)
    duplicate_rows = 0
    if row_count and columns:
        duplicate_rows = int(data.duplicated(keep="first").sum())
    memory_bytes = int(frame.memory_usage(deep=True).sum()) if row_count or columns else 0
    return DatasetProfile(
        filename=loaded.filename,
        row_count=row_count,
        column_count=len(columns),
        memory_bytes=memory_bytes,
        duplicate_rows=duplicate_rows,
        missing_cells=missing_cells,
        missing_percentage=round((missing_cells / cells) if cells else 0.0, 6),
        columns=profiles,
        sample_records=_samples(data, profiles, settings) if not settings.hide_samples else [],
        encoding=loaded.encoding,
        delimiter=loaded.delimiter if loaded.delimiter != "\t" else "\\t",
        rejected_rows=len(loaded.rejected),
        rejection_reasons=rejection_counts(loaded.rejected),
        warnings=list(loaded.warnings),
        fingerprint=loaded.fingerprint,
        rows_not_loaded=loaded.rows_not_loaded,
        sampled=bool(settings.sample_size is not None and row_count > settings.sample_size),
        sample_size=settings.sample_size if settings.sample_size is not None and row_count > settings.sample_size else None,
        sample_seed=settings.seed if settings.sample_size is not None and row_count > settings.sample_size else None,
    )


def _samples(data: pd.DataFrame, profiles, settings: AnalysisSettings) -> list[dict]:
    redacted = {profile.name for profile in profiles if profile.redacted}
    records = []
    for _, row in data.head(3).iterrows():
        item = {}
        for column in data.columns:
            if column in redacted:
                item[column] = "[redacted]"
                continue
            value = row[column]
            item[column] = None if pd.isna(value) else str(value)
        records.append(item)
    if settings.show_rows:
        return records
    return records
