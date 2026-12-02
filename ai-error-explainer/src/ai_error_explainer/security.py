"""Path, environment, and command guards.

A scrubbed subprocess is not a security sandbox. Callers must say so in reports.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

from ai_error_explainer.errors import ExecutionRefused, PatchError

SECRET_MARKERS = ("KEY", "TOKEN", "SECRET", "PASSWORD", "CREDENTIAL", "PASSWD", "AUTH")
KEEP_ENV = {
    "PATH",
    "PATHEXT",
    "SYSTEMROOT",
    "WINDIR",
    "COMSPEC",
    "SYSTEMDRIVE",
    "TEMP",
    "TMP",
    "HOME",
    "USERPROFILE",
    "HOMEDRIVE",
    "HOMEPATH",
    "APPDATA",
    "LOCALAPPDATA",
    "PROGRAMFILES",
    "PROGRAMDATA",
    "OS",
    "NUMBER_OF_PROCESSORS",
    "PROCESSOR_ARCHITECTURE",
    "PROCESSOR_IDENTIFIER",
}
SHELL_META = re.compile(r"&&|\|\||[;|<>`]|\n|\r")
BLOCKED_SNIPPETS = (
    "pip install",
    "pip3 install",
    "conda install",
    "curl ",
    "wget ",
    "invoke-webrequest",
    "iwr ",
    "powershell",
    "cmd.exe",
    "rm -rf",
    "remove-item",
    "del /",
)


def scrub_env(source: dict[str, str] | None = None) -> dict[str, str]:
    """Return an environment that drops API keys and other secret-looking variables."""

    raw = source if source is not None else dict(os.environ)
    cleaned: dict[str, str] = {}
    for key, value in raw.items():
        upper = key.upper()
        if any(marker in upper for marker in SECRET_MARKERS):
            continue
        if upper in KEEP_ENV:
            cleaned[key] = value
    cleaned["PYTHONNOUSERSITE"] = "1"
    cleaned["PYTHONDONTWRITEBYTECODE"] = "1"
    cleaned["PYTHONUTF8"] = "1"
    cleaned["PYTHONIOENCODING"] = "utf-8"
    return cleaned


def scrub_text(text: str, secrets: list[str]) -> str:
    redacted = text
    for secret in secrets:
        if secret:
            redacted = redacted.replace(secret, "[redacted]")
    return redacted


def resolve_inside(root: Path, relative: str) -> Path:
    """Resolve a relative path and reject anything outside root."""

    if not relative or relative.startswith(("/", "\\")):
        raise PatchError(f"Refusing to touch {relative!r}.")
    path = Path(relative)
    if path.is_absolute() or ".." in path.parts:
        raise PatchError(f"Refusing to touch {relative!r}.")
    root_resolved = root.resolve()
    candidate = (root_resolved / path).resolve()
    if candidate != root_resolved and root_resolved not in candidate.parents:
        raise PatchError(f"Refusing to touch {relative!r}.")
    return candidate


def is_test_path(relative: str) -> bool:
    path = Path(relative)
    name = path.name
    if name == "conftest.py" or name.startswith("test_") or name.endswith("_test.py"):
        return True
    return any(part in {"tests", "testing"} for part in path.parts)


def prepare_command(command: str, interpreter: str) -> list[str]:
    """Turn a single pytest or python command into an argument list.

    Shell metacharacters and installers are rejected. A command that starts
    with pytest runs as the current interpreter's pytest module.
    """

    import shlex

    stripped = command.strip()
    if not stripped:
        raise ExecutionRefused("The test command is empty.")
    if SHELL_META.search(stripped):
        raise ExecutionRefused(
            "The test command must be a single command without shell operators."
        )
    lowered = stripped.lower()
    if any(snippet in lowered for snippet in BLOCKED_SNIPPETS):
        raise ExecutionRefused(
            "The test command looks like an installer or a shell command. "
            "The tool does not install packages or start a shell."
        )
    parts = shlex.split(stripped, posix=True)
    if not parts:
        raise ExecutionRefused("The test command is empty.")
    executable = Path(parts[0]).name.lower()
    if executable in {"pytest", "pytest.exe"}:
        return [interpreter, "-m", "pytest", *parts[1:]]
    if executable in {"python", "python.exe", "python3", "py"}:
        return [interpreter, *parts[1:]]
    raise ExecutionRefused(
        "Only pytest and python commands can run. "
        f"Received {parts[0]!r}."
    )
