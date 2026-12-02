"""Check that a unified diff is small, local, and syntactically valid."""

from __future__ import annotations

import ast
import difflib
import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path

from ai_error_explainer.errors import PatchError
from ai_error_explainer.patches.patch_applier import apply_unified_diff
from ai_error_explainer.security import is_test_path, resolve_inside

_HEADER = re.compile(r"^--- a/(.+)$", re.MULTILINE)


@dataclass
class PatchValidation:
    ok: bool
    relative_path: str = ""
    reasons: list[str] = field(default_factory=list)
    patched_text: str = ""


def make_unified_diff(relative: str, before: str, after: str) -> str:
    before_lines = _normalize(before).splitlines(keepends=True)
    after_lines = _normalize(after).splitlines(keepends=True)
    diff = difflib.unified_diff(
        before_lines,
        after_lines,
        fromfile=f"a/{relative}",
        tofile=f"b/{relative}",
    )
    return "".join(diff)


def unified_diff_round_trip(before: str, after: str) -> bool:
    before_n = _normalize(before)
    after_n = _normalize(after)
    if before_n == after_n:
        return False
    diff = make_unified_diff("file.py", before_n, after_n)
    if not diff.strip():
        return False
    try:
        applied = apply_unified_diff(before_n, diff)
    except PatchError:
        return False
    return applied == after_n


def patch_hash(diff: str) -> str:
    return hashlib.sha256(diff.encode("utf-8")).hexdigest()


def diff_target(diff: str) -> str:
    match = _HEADER.search(diff)
    if not match:
        raise PatchError("The diff does not name a file.")
    return match.group(1).replace("\\", "/")


def validate_diff(diff: str, project_root: Path, sources: dict[str, str]) -> PatchValidation:
    """Validate a diff against the in-memory project sources.

    sources maps relative posix paths to normalized file text.
    """

    if not diff or not diff.strip():
        return PatchValidation(ok=False, reasons=["The diff is empty."])
    try:
        relative = diff_target(diff)
        resolve_inside(project_root, relative)
    except PatchError as exc:
        return PatchValidation(ok=False, reasons=[str(exc)])
    if is_test_path(relative):
        return PatchValidation(
            ok=False,
            relative_path=relative,
            reasons=["The diff changes a test file. Tests are not modified to make them pass."],
        )
    if relative not in sources:
        return PatchValidation(ok=False, relative_path=relative, reasons=[f"{relative} is not in the project index."])
    try:
        patched = apply_unified_diff(sources[relative], diff)
        ast.parse(patched)
    except (PatchError, SyntaxError) as exc:
        return PatchValidation(ok=False, relative_path=relative, reasons=[str(exc)])
    return PatchValidation(ok=True, relative_path=relative, patched_text=patched)


def _normalize(text: str) -> str:
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    if normalized and not normalized.endswith("\n"):
        normalized += "\n"
    return normalized
