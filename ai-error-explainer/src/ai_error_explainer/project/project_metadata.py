"""Hashes, git revision, and the metadata stored in a report."""

from __future__ import annotations

import hashlib
import platform
import subprocess
import sys
from pathlib import Path

from ai_error_explainer.project.dependency_inspector import declared_dependencies, dependency_files, detect_test_framework
from ai_error_explainer.project.scanner import ProjectIndex
from ai_error_explainer.schemas.execution import ProjectMetadata


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    digest.update(path.read_bytes())
    return digest.hexdigest()


def git_revision(root: Path) -> str | None:
    """Return HEAD only when root itself is a git repository."""

    if not (root / ".git").exists():
        return None
    try:
        completed = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=root,
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if completed.returncode != 0:
        return None
    revision = completed.stdout.strip()
    return revision or None


def hash_python_files(root: Path, files: list[Path]) -> dict[str, str]:
    hashes: dict[str, str] = {}
    for path in files:
        try:
            hashes[path.relative_to(root).as_posix()] = file_sha256(path)
        except OSError:
            continue
    return hashes


def build_metadata(index: ProjectIndex) -> ProjectMetadata:
    return ProjectMetadata(
        root=str(index.root),
        python_files=[path.relative_to(index.root).as_posix() for path in index.python_files],
        test_files=[path.relative_to(index.root).as_posix() for path in index.test_files],
        dependency_files=[path.relative_to(index.root).as_posix() for path in index.dependency_files],
        test_framework=index.framework,
        file_count=len(index.files),
        revision=git_revision(index.root),
        file_hashes=hash_python_files(index.root, index.python_files),
        dependencies=declared_dependencies(index.root),
    )


def runtime_versions() -> tuple[str, str, str | None]:
    python_version = sys.version.split()[0]
    system = platform.platform()
    try:
        import pytest

        pytest_version = pytest.__version__
    except Exception:
        pytest_version = None
    return python_version, system, pytest_version


def framework_from_index(root: Path, python_files: list[Path]) -> str | None:
    return detect_test_framework(root, python_files)


def dependency_file_list(root: Path) -> list[Path]:
    return dependency_files(root)
