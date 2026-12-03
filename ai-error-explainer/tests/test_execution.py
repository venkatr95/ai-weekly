"""Process classification, timeouts, and the Docker command line."""

from pathlib import Path

import pytest

from ai_error_explainer.errors import IsolationError
from ai_error_explainer.execution import sandbox_manager
from ai_error_explainer.execution.sandbox_manager import docker_argv, require_docker
from ai_error_explainer.execution.test_runner import classify_completed, run_test_command
from ai_error_explainer.execution.workspace_manager import copy_project
from ai_error_explainer.schemas.execution import TestStatus


def test_classify_exit_codes() -> None:
    passed = classify_completed(
        "pytest",
        "targeted",
        0,
        "1 passed",
        "",
        0.1,
        False,
        "2026-12-03T00:00:00+00:00",
    )
    assert passed.status == TestStatus.passed
    assert passed.tests_passed == 1
    assert passed.started_at == "2026-12-03T00:00:00+00:00"

    missing = classify_completed("pytest", "targeted", 5, "no tests ran", "", 0.1, False)
    assert missing.status == TestStatus.not_run

    pytest_missing = classify_completed(
        "pytest",
        "targeted",
        1,
        "",
        "No module named pytest",
        0.1,
        False,
    )
    assert pytest_missing.status == TestStatus.environment_error

    timed = classify_completed("pytest", "targeted", None, "", "", 1.0, True)
    assert timed.status == TestStatus.timed_out


def test_docker_argv_is_restricted_and_does_not_invoke_docker(tmp_path: Path) -> None:
    argv = docker_argv(tmp_path, ["C:\\Python\\python.exe", "-m", "pytest", "-q"])
    assert argv[0] == "docker"
    assert "--network" in argv and argv[argv.index("--network") + 1] == "none"
    assert "--cap-drop" in argv and "ALL" in argv
    assert "no-new-privileges" in argv
    assert "--read-only" in argv
    assert argv[argv.index("-w") + 1] == "/work"
    assert "python" in argv
    assert "C:\\Python\\python.exe" not in argv


def test_require_docker_does_not_fall_back(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sandbox_manager, "docker_available", lambda: False)
    with pytest.raises(IsolationError):
        require_docker()


def test_copy_skips_a_workspace_inside_the_project(tmp_path: Path) -> None:
    project = tmp_path / "proj"
    project.mkdir()
    (project / "app.py").write_text("x = 1\n", encoding="utf-8")
    destination = project / "sessions" / "workspace"
    copied = copy_project(project, destination)
    assert (copied / "app.py").read_text(encoding="utf-8") == "x = 1\n"
    assert not (copied / "sessions").exists()


def test_timeout_kills_a_sleeping_test(tmp_path: Path) -> None:
    (tmp_path / "slow.py").write_text(
        "import time\n\ndef slow():\n    time.sleep(30)\n    return 1\n",
        encoding="utf-8",
    )
    tests = tmp_path / "tests"
    tests.mkdir()
    (tests / "test_slow.py").write_text(
        "from slow import slow\n\ndef test_slow():\n    assert slow() == 1\n",
        encoding="utf-8",
    )
    result = run_test_command(
        "pytest tests/test_slow.py -q --tb=line",
        tmp_path,
        1,
        stage="baseline",
        execution="workspace",
    )
    assert result.status == TestStatus.timed_out
    assert result.duration_seconds < 15
    assert result.started_at.endswith("+00:00")
