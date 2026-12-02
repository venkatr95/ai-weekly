"""Select workspace or Docker execution. Never fall back silently."""

from __future__ import annotations

import subprocess
from pathlib import Path

from ai_error_explainer.errors import IsolationError
from ai_error_explainer.execution.resource_limits import DEFAULT_CPUS, DEFAULT_DOCKER_IMAGE, DEFAULT_MEMORY_MB

def docker_available() -> bool:
    try:
        completed = subprocess.run(
            ["docker", "version"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return completed.returncode == 0


def require_docker() -> None:
    if not docker_available():
        raise IsolationError(
            "Docker is not available. Refusing to run the test command on the host. "
            "Use --execution workspace only for a project you trust, or use diagnosis-only mode."
        )


def docker_argv(
    workspace: Path,
    inner: list[str],
    *,
    image: str = DEFAULT_DOCKER_IMAGE,
    memory_mb: int = DEFAULT_MEMORY_MB,
    cpus: str = DEFAULT_CPUS,
) -> list[str]:
    command = list(inner)
    executable = Path(command[0]).name.lower()
    if executable.startswith("python"):
        command[0] = "python"
    mount = workspace.resolve().as_posix()
    return [
        "docker",
        "run",
        "--rm",
        "--network",
        "none",
        "--cpus",
        cpus,
        "--memory",
        f"{memory_mb}m",
        "--pids-limit",
        "128",
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges",
        "--read-only",
        "--tmpfs",
        "/tmp:rw,noexec,nosuid,size=64m",
        "-v",
        f"{mount}:/work",
        "-w",
        "/work",
        image,
        *command,
    ]
