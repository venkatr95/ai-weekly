"""Index a Python project without reading virtual environments or build output."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ai_error_explainer.errors import ExplainerError
from ai_error_explainer.project.dependency_inspector import dependency_files, detect_test_framework
from ai_error_explainer.project.file_filter import iter_project_files
from ai_error_explainer.security import is_test_path


@dataclass
class ProjectIndex:
    root: Path
    files: list[Path]
    python_files: list[Path]
    test_files: list[Path]
    dependency_files: list[Path]
    framework: str | None
    truncated: bool


def scan_project(project: Path, max_files: int = 200) -> ProjectIndex:
    root = project.expanduser().resolve()
    if not root.is_dir():
        raise ExplainerError(f"Project directory does not exist: {root}")
    if max_files < 1:
        raise ExplainerError("--max-files must be at least 1.")
    files, truncated = iter_project_files(root, max_files=max_files)
    python_files = [path for path in files if path.suffix == ".py"]
    test_files = [
        path for path in python_files if is_test_path(path.relative_to(root).as_posix())
    ]
    deps = [path for path in dependency_files(root) if path in files or path.is_file()]
    # Dependency manifests are useful even when the file cap stopped the walk early.
    for path in dependency_files(root):
        if path not in deps:
            deps.append(path)
    return ProjectIndex(
        root=root,
        files=files,
        python_files=python_files,
        test_files=test_files,
        dependency_files=deps,
        framework=detect_test_framework(root, python_files),
        truncated=truncated,
    )
