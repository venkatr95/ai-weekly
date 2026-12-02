"""Read dependency names from project metadata without installing anything."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

_REQUIREMENT = re.compile(r"^\s*([A-Za-z0-9_.-]+)")


def dependency_files(root: Path) -> list[Path]:
    names = ("requirements.txt", "requirements-dev.txt", "pyproject.toml", "Pipfile", "setup.cfg", "setup.py")
    return [root / name for name in names if (root / name).is_file()]


def declared_dependencies(root: Path) -> list[str]:
    packages: list[str] = []
    requirements = root / "requirements.txt"
    if requirements.is_file():
        for raw in requirements.read_text(encoding="utf-8", errors="replace").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or line.startswith("-"):
                continue
            match = _REQUIREMENT.match(line)
            if match:
                packages.append(match.group(1))
    pyproject = root / "pyproject.toml"
    if pyproject.is_file():
        try:
            data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
        except (OSError, tomllib.TOMLDecodeError):
            data = {}
        project = data.get("project") if isinstance(data, dict) else None
        deps = project.get("dependencies") if isinstance(project, dict) else None
        if isinstance(deps, list):
            for item in deps:
                if isinstance(item, str):
                    match = _REQUIREMENT.match(item)
                    if match:
                        packages.append(match.group(1))
    seen: set[str] = set()
    ordered: list[str] = []
    for name in packages:
        key = name.lower()
        if key in seen:
            continue
        seen.add(key)
        ordered.append(name)
    return ordered


def detect_test_framework(root: Path, python_files: list[Path]) -> str | None:
    if (root / "pytest.ini").is_file() or (root / "conftest.py").is_file():
        return "pytest"
    pyproject = root / "pyproject.toml"
    if pyproject.is_file():
        try:
            data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
        except (OSError, tomllib.TOMLDecodeError):
            data = {}
        tool = data.get("tool") if isinstance(data, dict) else None
        if isinstance(tool, dict) and "pytest" in tool:
            return "pytest"
    for path in python_files:
        relative = path.relative_to(root).as_posix()
        name = path.name
        if name.startswith("test_") or name.endswith("_test.py") or relative.startswith("tests/"):
            return "pytest"
    if any(name.lower() == "pytest" for name in declared_dependencies(root)):
        return "pytest"
    return None
