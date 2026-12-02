"""Copy a project into a session workspace. The original tree is not modified."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

from ai_error_explainer.patches.diff_validator import validate_diff
from ai_error_explainer.project.file_filter import DEFAULT_EXCLUDED_DIRS
from ai_error_explainer.security import resolve_inside

def copy_project(source: Path, destination: Path) -> Path:
    source = source.resolve()
    destination = destination.resolve()
    if destination.exists():
        shutil.rmtree(destination)
    destination.mkdir(parents=True)
    for dirpath, dirnames, filenames in os.walk(source):
        current = Path(dirpath).resolve()
        if _is_inside(current, destination):
            dirnames[:] = []
            continue
        dirnames[:] = [
            name
            for name in dirnames
            if name not in DEFAULT_EXCLUDED_DIRS
            and not (current / name).is_symlink()
            and not _is_inside((current / name).resolve(), destination)
        ]
        for filename in filenames:
            path = current / filename
            if path.is_symlink():
                continue
            relative = path.relative_to(source)
            target = destination / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, target)
    return destination


def read_tree_text(root: Path) -> dict[str, str]:
    sources: dict[str, str] = {}
    for dirpath, dirnames, filenames in os.walk(root):
        current = Path(dirpath)
        dirnames[:] = [name for name in dirnames if name not in DEFAULT_EXCLUDED_DIRS]
        for filename in filenames:
            if not filename.endswith(".py"):
                continue
            path = current / filename
            if path.is_symlink():
                continue
            relative = path.relative_to(root).as_posix()
            sources[relative] = path.read_text(encoding="utf-8").replace("\r\n", "\n")
    return sources


def apply_diff(workspace: Path, diff: str) -> str:
    sources = read_tree_text(workspace)
    # Normalize so the diff, which was built from normalized text, matches.
    normalized = {}
    for relative, text in sources.items():
        if text and not text.endswith("\n"):
            text += "\n"
        normalized[relative] = text
    validation = validate_diff(diff, workspace, normalized)
    if not validation.ok:
        from ai_error_explainer.errors import PatchError

        raise PatchError(" ".join(validation.reasons))
    target = resolve_inside(workspace, validation.relative_path)
    target.write_text(validation.patched_text, encoding="utf-8", newline="\n")
    return validation.relative_path


def _is_inside(path: Path, root: Path) -> bool:
    """True when path is root or a directory created under it."""

    return path == root or root in path.parents


def discard_tree(path: Path | None) -> None:
    if path is None or not path.exists():
        return
    shutil.rmtree(path)
