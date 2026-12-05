"""Encoding, delimiters, quotes, and malformed rows."""

from pathlib import Path

import pytest

from csv_detective.config import AnalysisSettings
from csv_detective.errors import DetectiveError
from csv_detective.ingestion.csv_loader import load_csv
from csv_detective.ingestion.encoding_detector import decode_bytes


def test_semicolon_delimiter_and_duplicate_headers(tmp_path: Path) -> None:
    path = tmp_path / "wide.csv"
    path.write_text("city;city;amount\nNorth;South;1\n", encoding="utf-8")
    loaded = load_csv(path, AnalysisSettings())
    assert loaded.delimiter == ";"
    assert list(loaded.frame.columns[:2]) == ["city", "city__2"]
    assert any("Duplicate column" in warning for warning in loaded.warnings)


def test_quoted_comma_and_newline(tmp_path: Path) -> None:
    path = tmp_path / "notes.csv"
    path.write_text('name,note\nAda,"hello, world"\nGrace,"line\nbreak"\n', encoding="utf-8")
    loaded = load_csv(path, AnalysisSettings())
    assert loaded.frame["note"].tolist() == ["hello, world", "line\nbreak"]
    assert loaded.frame["__csv_line__"].tolist() == [2, 3]


def test_malformed_rows_are_reported(tmp_path: Path) -> None:
    path = tmp_path / "broken.csv"
    path.write_text("date,units\n2026-01-01,10\n2026-01-02,11,extra\n2026-01-03,12\n", encoding="utf-8")
    loaded = load_csv(path, AnalysisSettings())
    assert len(loaded.frame) == 2
    assert loaded.rejected[0].line_number == 3
    assert "expected 2 fields, found 3" in loaded.rejected[0].reason


def test_empty_file(tmp_path: Path) -> None:
    path = tmp_path / "empty.csv"
    path.write_text("", encoding="utf-8")
    loaded = load_csv(path, AnalysisSettings())
    assert loaded.frame.empty
    assert loaded.warnings == ["The file is empty."]


def test_cp1252_fallback() -> None:
    text, encoding, warnings = decode_bytes(bytes([0x63, 0x61, 0x66, 0xE9]), None)
    assert encoding == "cp1252"
    assert "caf" in text
    assert warnings


def test_explicit_encoding_failure(tmp_path: Path) -> None:
    path = tmp_path / "latin.csv"
    path.write_bytes(bytes([0x63, 0x61, 0x66, 0xE9, 0x2C, 0x31, 0x0A]))
    with pytest.raises(DetectiveError):
        load_csv(path, AnalysisSettings(encoding="utf-8"))


def test_max_rows_reports_the_remainder(tmp_path: Path) -> None:
    path = tmp_path / "many.csv"
    lines = ["value"] + [str(item) for item in range(5)]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    loaded = load_csv(path, AnalysisSettings(max_rows=2))
    assert len(loaded.frame) == 2
    assert loaded.rows_not_loaded == 3
