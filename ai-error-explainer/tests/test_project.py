"""The scanner skips virtual environments, caches, and git metadata."""

from pathlib import Path

from ai_error_explainer.project.dependency_inspector import declared_dependencies, detect_test_framework
from ai_error_explainer.project.scanner import scan_project


def test_scanner_skips_excluded_directories(tmp_path: Path) -> None:
    (tmp_path / "app.py").write_text("def value():\n    return 1\n", encoding="utf-8")
    tests = tmp_path / "tests"
    tests.mkdir()
    (tests / "test_app.py").write_text("def test_value():\n    assert True\n", encoding="utf-8")
    (tmp_path / "requirements.txt").write_text("pytest==8.4.0\n", encoding="utf-8")
    for name in (".venv", "venv", "__pycache__", ".pytest_cache", ".git", "node_modules", "dist", "build"):
        directory = tmp_path / name
        directory.mkdir()
        (directory / "hidden.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / ".gitignore").write_text("secret.py\n", encoding="utf-8")
    (tmp_path / "secret.py").write_text("token = 'x'\n", encoding="utf-8")

    index = scan_project(tmp_path)
    relative = {path.relative_to(index.root).as_posix() for path in index.python_files}
    assert relative == {"app.py", "tests/test_app.py"}
    assert index.framework == "pytest"
    assert any(path.name == "requirements.txt" for path in index.dependency_files)


def test_declared_dependencies_keep_version_specifiers(tmp_path: Path) -> None:
    (tmp_path / "requirements.txt").write_text(
        "\n".join(
            [
                "# comment",
                "-r other.txt",
                "pytest==8.4.0",
                "typer>=0.12",
                "pydantic[email]==2.14.1  # pin",
                "pytest==9.0.0",
                "",
            ]
        ),
        encoding="utf-8",
    )
    (tmp_path / "pyproject.toml").write_text(
        '[project]\ndependencies = ["click==8.1.8", "pytest>=8"]\n',
        encoding="utf-8",
    )
    assert declared_dependencies(tmp_path) == [
        "pytest==8.4.0",
        "typer>=0.12",
        "pydantic[email]==2.14.1",
        "click==8.1.8",
    ]


def test_framework_detects_versioned_pytest_requirement(tmp_path: Path) -> None:
    (tmp_path / "requirements.txt").write_text("Pytest==8.4.0\n", encoding="utf-8")
    app = tmp_path / "app.py"
    app.write_text("x = 1\n", encoding="utf-8")
    assert detect_test_framework(tmp_path, [app]) == "pytest"
