"""Diff validation refuses test edits and paths outside the workspace."""

from pathlib import Path

import pytest

from ai_error_explainer.errors import PatchError
from ai_error_explainer.patches.diff_validator import make_unified_diff, validate_diff
from ai_error_explainer.patches.patch_applier import apply_unified_diff


def test_round_trip_apply() -> None:
    before = "def value():\n    return 1\n"
    after = "def value():\n    return 2\n"
    diff = make_unified_diff("app.py", before, after)
    assert apply_unified_diff(before, diff) == after
    assert diff.startswith("--- a/app.py")


def test_context_mismatch_is_rejected() -> None:
    before = "def value():\n    return 1\n"
    other = "def value():\n    return 9\n"
    diff = make_unified_diff("app.py", before, "def value():\n    return 2\n")
    with pytest.raises(PatchError):
        apply_unified_diff(other, diff)


def test_validate_rejects_test_files_and_parent_paths(tmp_path: Path) -> None:
    source = "def value():\n    return 1\n"
    (tmp_path / "app.py").write_text(source, encoding="utf-8")
    test_diff = make_unified_diff("tests/test_app.py", source, "def value():\n    return 2\n")
    rejected = validate_diff(test_diff, tmp_path, {"tests/test_app.py": source, "app.py": source})
    assert not rejected.ok
    assert "test file" in " ".join(rejected.reasons)

    escape = make_unified_diff("../secret.py", source, "def value():\n    return 2\n")
    escaped = validate_diff(escape, tmp_path, {"app.py": source})
    assert not escaped.ok


def test_validate_accepts_a_local_source_edit(tmp_path: Path) -> None:
    source = "def value():\n    return 1\n"
    (tmp_path / "app.py").write_text(source, encoding="utf-8")
    diff = make_unified_diff("app.py", source, "def value():\n    return 2\n")
    result = validate_diff(diff, tmp_path, {"app.py": source})
    assert result.ok
    assert "return 2" in result.patched_text
