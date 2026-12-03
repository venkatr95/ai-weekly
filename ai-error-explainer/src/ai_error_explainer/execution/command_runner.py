"""Run one argv list with a timeout and a scrubbed environment."""

from __future__ import annotations

import logging
import os
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from ai_error_explainer.security import scrub_env

logger = logging.getLogger(__name__)

_CREATE_NEW_PROCESS_GROUP = 0x00000200


@dataclass
class ProcessResult:
    argv: list[str]
    exit_code: int | None
    stdout: str
    stderr: str
    duration_seconds: float
    timed_out: bool
    started_at: str


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def run_argv(argv: list[str], cwd: Path, timeout: float, env: dict[str, str] | None = None) -> ProcessResult:
    started_at = utc_now()
    started = time.monotonic()
    child_env = env if env is not None else scrub_env()
    logger.info("run %s cwd=%s timeout=%s", argv, cwd, timeout)
    flags = _CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
    try:
        process = subprocess.Popen(
            argv,
            cwd=cwd,
            env=child_env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            creationflags=flags,
        )
    except FileNotFoundError as exc:
        return ProcessResult(argv, None, "", str(exc), time.monotonic() - started, False, started_at)
    try:
        out, err = process.communicate(timeout=timeout)
        return ProcessResult(
            argv,
            process.returncode,
            _decode(out),
            _decode(err),
            time.monotonic() - started,
            False,
            started_at,
        )
    except subprocess.TimeoutExpired:
        _kill_tree(process)
        try:
            out, err = process.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            out, err = process.communicate()
        return ProcessResult(argv, None, _decode(out), _decode(err), time.monotonic() - started, True, started_at)


def _kill_tree(process: subprocess.Popen) -> None:
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/F", "/T", "/PID", str(process.pid)],
            capture_output=True,
            check=False,
        )
        return
    process.kill()


def _decode(payload: bytes | None) -> str:
    if not payload:
        return ""
    return payload.decode("utf-8", errors="replace")


def host_interpreter() -> str:
    return sys.executable
