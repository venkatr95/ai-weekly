"""Load a CSV without dropping a malformed row quietly."""

from __future__ import annotations

import csv
import hashlib
from dataclasses import dataclass, field

import pandas as pd

from csv_detective.config import LINE, AnalysisSettings
from csv_detective.errors import DetectiveError
from csv_detective.ingestion.delimiter_detector import detect_delimiter
from csv_detective.ingestion.encoding_detector import decode_bytes
from csv_detective.ingestion.schema_detector import unique_column_names


@dataclass
class RejectedRow:
    line_number: int
    reason: str


@dataclass
class LoadedTable:
    frame: pd.DataFrame
    filename: str
    encoding: str
    delimiter: str
    warnings: list[str] = field(default_factory=list)
    rejected: list[RejectedRow] = field(default_factory=list)
    fingerprint: str = ""
    rows_not_loaded: int = 0
    sampled: bool = False
    source_row_count: int = 0


class _PhysicalLines:
    """Yield one physical line at a time so a quoted newline keeps its start line."""

    def __init__(self, text: str) -> None:
        self.lines = text.splitlines(keepends=True)
        self.pos = 0

    def __iter__(self) -> _PhysicalLines:
        return self

    def __next__(self) -> str:
        if self.pos >= len(self.lines):
            raise StopIteration
        line = self.lines[self.pos]
        self.pos += 1
        return line


def load_csv(path, settings: AnalysisSettings) -> LoadedTable:
    payload = path.read_bytes()
    if not payload.strip():
        return LoadedTable(
            frame=_empty_frame([]),
            filename=path.name,
            encoding=settings.encoding or "utf-8",
            delimiter=settings.delimiter or ",",
            warnings=["The file is empty."],
            fingerprint=hashlib.sha256(payload).hexdigest(),
        )
    text, encoding, warnings = decode_bytes(payload, settings.encoding)
    delimiter, delimiter_warnings = detect_delimiter(text, settings.delimiter)
    warnings.extend(delimiter_warnings)
    physical = _PhysicalLines(text)
    reader = csv.reader(physical, delimiter=delimiter, doublequote=True, skipinitialspace=False)
    header: list[str] | None = None
    header_line = 0
    previous_end = 0
    records: list[list[str]] = []
    line_numbers: list[int] = []
    rejected: list[RejectedRow] = []
    rows_not_loaded = 0
    try:
        for row in reader:
            end = physical.pos
            start = previous_end + 1
            previous_end = end
            if header is None:
                if not any(cell.strip() for cell in row):
                    rejected.append(RejectedRow(start, "The header line is empty."))
                    continue
                header = row
                header_line = start
                continue
            if not any(cell.strip() for cell in row):
                rejected.append(RejectedRow(start, "empty line"))
                continue
            if len(row) != len(header):
                rejected.append(
                    RejectedRow(start, f"expected {len(header)} fields, found {len(row)}")
                )
                continue
            if len(records) >= settings.max_rows:
                rows_not_loaded += 1
                continue
            records.append([cell.replace("\r\n", "\n").replace("\r", "\n") for cell in row])
            line_numbers.append(start)
    except csv.Error as exc:
        raise DetectiveError(f"The CSV could not be parsed: {exc}") from exc
    if header is None:
        warnings.append("No header row was found.")
        names: list[str] = []
    else:
        names, name_warnings = unique_column_names(header)
        warnings.extend(name_warnings)
        if header_line != 1:
            warnings.append(f"The header was read from line {header_line}.")
    frame = pd.DataFrame(records, columns=names)
    if names:
        frame = _apply_markers(frame, settings.missing_markers)
    frame[LINE] = line_numbers
    source_row_count = len(records) + rows_not_loaded
    sampled = False
    if settings.sample_size is not None and len(frame) > settings.sample_size:
        # Quality checks keep the loaded frame. A copy is sampled later.
        sampled = True
    if rows_not_loaded:
        warnings.append(
            f"{rows_not_loaded} data rows were not loaded because --max-rows is {settings.max_rows}."
        )
    return LoadedTable(
        frame=frame,
        filename=path.name,
        encoding=encoding,
        delimiter=delimiter,
        warnings=warnings,
        rejected=rejected,
        fingerprint=hashlib.sha256(payload).hexdigest(),
        rows_not_loaded=rows_not_loaded,
        sampled=sampled,
        source_row_count=source_row_count,
    )


def user_columns(frame: pd.DataFrame) -> list[str]:
    return [column for column in frame.columns if column != LINE]


def analysis_frame(loaded: LoadedTable, settings: AnalysisSettings) -> pd.DataFrame:
    """Return the frame used for statistical checks. Quality checks use the full load."""

    frame = loaded.frame
    if settings.sample_size is None or len(frame) <= settings.sample_size:
        return frame
    return frame.sample(settings.sample_size, random_state=settings.seed).sort_index()


def _apply_markers(frame: pd.DataFrame, markers: tuple[str, ...]) -> pd.DataFrame:
    cleaned = frame.copy()
    marker_set = set(markers)
    for column in cleaned.columns:
        cleaned[column] = cleaned[column].map(lambda value: _mark(value, marker_set))
    return cleaned


def _mark(value: object, markers: set[str]) -> object:
    if value is None:
        return pd.NA
    text = str(value)
    if text in markers:
        return pd.NA
    return text


def _empty_frame(columns: list[str]) -> pd.DataFrame:
    frame = pd.DataFrame(columns=columns)
    frame[LINE] = []
    return frame


def rejection_counts(rejected: list[RejectedRow]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for item in rejected:
        counts[item.reason] = counts.get(item.reason, 0) + 1
    return counts


