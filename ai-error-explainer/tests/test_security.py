"""Command and path guards."""

from pathlib import Path

import pytest

from ai_error_explainer.errors import ExecutionRefused, PatchError
from ai_error_explainer.execution.command_runner import host_interpreter
from ai_error_explainer.security import is_test_path, prepare_command, resolve_inside, scrub_env, scrub_text


def test_scrub_env_drops_secrets_and_keeps_path() -> None:
    cleaned = scrub_env(
        {
            "PATH": "C:\\Python",
            "SYSTEMROOT": "C:\\Windows",
            "XAI_API_KEY": "secret-value",
            "DATABASE_PASSWORD": "pw",
            "HOME": "C:\\Users\\dev",
        }
    )
    assert cleaned["PATH"] == "C:\\Python"
    assert cleaned["SYSTEMROOT"] == "C:\\Windows"
    assert "XAI_API_KEY" not in cleaned
    assert "DATABASE_PASSWORD" not in cleaned
    assert cleaned["PYTHONNOUSERSITE"] == "1"
    assert "PYTHONPATH" not in cleaned
    assert "secret-value" not in " ".join(cleaned.values())


def test_scrub_text_redacts_known_secrets() -> None:
    assert scrub_text("token secret-value used", ["secret-value"]) == "token [redacted] used"


def test_prepare_command_rewrites_pytest() -> None:
    argv = prepare_command('pytest tests/test_discount.py -q --tb=short', host_interpreter())
    assert argv[:3] == [host_interpreter(), "-m", "pytest"]
    assert argv[3:] == ["tests/test_discount.py", "-q", "--tb=short"]


def test_prepare_command_rejects_shell_and_installers() -> None:
    for command in (
        "pytest tests && rm -rf /",
        "pip install pytest",
        "curl https://example.test",
        "powershell -c Get-Process",
        "make test",
    ):
        with pytest.raises(ExecutionRefused):
            prepare_command(command, host_interpreter())


def test_resolve_inside_rejects_escape() -> None:
    root = Path.cwd()
    with pytest.raises(PatchError):
        resolve_inside(root, "../outside.py")
    with pytest.raises(PatchError):
        resolve_inside(root, "/tmp/outside.py")


def test_test_paths() -> None:
    assert is_test_path("tests/test_discount.py")
    assert is_test_path("pkg/conftest.py")
    assert is_test_path("testing/helper.py")
    assert not is_test_path("discount.py")
