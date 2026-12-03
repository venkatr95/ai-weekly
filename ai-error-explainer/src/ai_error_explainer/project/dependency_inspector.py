"""Read declared requirements from project metadata without installing anything."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

_NAME = re.compile(r"([A-Za-z0-9][A-Za-z0-9_.-]*)")


def dependency_files(root: Path) -> list[Path]:
    names = ("requirements.txt", "requirements-dev.txt", "pyproject.toml", "Pipfile", "setup.cfg", "setup.py")
    return [root / name for name in names if (root / name).is_file()]


def requirement_name(spec: str) -> str:
    """Distribution name from a requirement, without the version or extras."""

    match = _NAME.search(spec)
    return match.group(1) if match else spec.strip()


def declared_dependencies(root: Path) -> list[str]:
    """Requirement strings, including version specifiers, extras, and markers."""

    packages: list[str] = []
    requirements = root / "requirements.txt"
    if requirements.is_file():
        for raw in requirements.read_text(encoding="utf-8", errors="replace").splitlines():
            spec = _requirement_line(raw)
            if spec is not None:
                packages.append(spec)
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
                    spec = item.strip()
                    if spec:
                        packages.append(spec)
    seen: set[str] = set()
    ordered: list[str] = []
    for spec in packages:
        key = requirement_name(spec).lower()
        if not key or key in seen:
            continue
        seen.add(key)
        ordered.append(spec)
    return ordered


def _requirement_line(raw: str) -> str | None:
    text = _strip_comment(raw).strip()
    if not text or text.startswith("#") or text.startswith("-"):
        return None
    if _NAME.search(text) is None:
        return None
    return text


def _strip_comment(raw: str) -> str:
    quote: str | None = None
    for index, char in enumerate(raw):
        if char in {"'", '"'}:
            if quote == char:
                quote = None
            elif quote is None:
                quote = char
        elif char == "#" and quote is None:
            return raw[:index]
    return raw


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
    if any(requirement_name(spec).lower() == "pytest" for spec in declared_dependencies(root)):
        return "pytest"
    return None
