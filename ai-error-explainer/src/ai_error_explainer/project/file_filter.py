"""Decide which files belong in a project index."""

from __future__ import annotations

import fnmatch
from pathlib import Path

DEFAULT_EXCLUDED_DIRS = {
    ".git",
    ".venv",
    "venv",
    "__pycache__",
    ".pytest_cache",
    "dist",
    "build",
    "node_modules",
    ".ai-error-explainer",
    ".tox",
    ".mypy_cache",
    ".ruff_cache",
    "site-packages",
    ".hg",
    ".svn",
}

MAX_FILE_BYTES = 200_000


def load_gitignore(root: Path) -> list[str]:
    path = root / ".gitignore"
    if not path.is_file():
        return []
    patterns: list[str] = []
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or line.startswith("!"):
            continue
        patterns.append(line)
    return patterns


def _matches_gitignore(relative: str, patterns: list[str]) -> bool:
    name = Path(relative).name
    for pattern in patterns:
        cleaned = pattern.rstrip("/")
        if fnmatch.fnmatch(relative, pattern) or fnmatch.fnmatch(relative, cleaned):
            return True
        if fnmatch.fnmatch(name, cleaned):
            return True
        if pattern.endswith("/") and (relative == cleaned or relative.startswith(cleaned + "/")):
            return True
    return False


def iter_project_files(root: Path, max_files: int, patterns: list[str] | None = None) -> tuple[list[Path], bool]:
    """Walk root and return files that are safe to index.

    The boolean is true when the walk stopped because of max_files.
    """

    gitignore = patterns if patterns is not None else load_gitignore(root)
    found: list[Path] = []
    truncated = False
    for dirpath, dirnames, filenames in os_walk(root):
        current = Path(dirpath)
        kept: list[str] = []
        for dirname in dirnames:
            if dirname in DEFAULT_EXCLUDED_DIRS:
                continue
            relative = (current / dirname).relative_to(root).as_posix()
            if _matches_gitignore(relative, gitignore) or _matches_gitignore(relative + "/", gitignore):
                continue
            kept.append(dirname)
        dirnames[:] = kept
        for filename in filenames:
            path = current / filename
            if path.is_symlink():
                continue
            relative = path.relative_to(root).as_posix()
            if _matches_gitignore(relative, gitignore):
                continue
            try:
                size = path.stat().st_size
            except OSError:
                continue
            if size > MAX_FILE_BYTES:
                continue
            found.append(path)
            if len(found) >= max_files:
                truncated = True
                return found, truncated
    return found, truncated


def os_walk(root: Path):
    import os

    return os.walk(root)
