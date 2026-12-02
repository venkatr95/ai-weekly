"""Describe the limits the selected execution mode actually enforces."""

from __future__ import annotations

import os

DEFAULT_TIMEOUT_SECONDS = 30.0
DEFAULT_MEMORY_MB = 512
DEFAULT_CPUS = "1.0"
DEFAULT_DOCKER_IMAGE = "python:3.12-slim"

NOT_EXECUTED = "Tests were not executed. This report does not claim that a fix works."
NOT_A_SANDBOX = (
    "Workspace mode copies the project and runs the command with a timeout and a scrubbed environment. "
    "It is not a security sandbox. Network access is not blocked in this mode."
)
DOCKER_LIMIT = (
    "Docker mode runs the command in a container with no network, dropped capabilities, and a memory cap. "
    "A container is not a complete security boundary."
)
DIAGNOSIS_ONLY = "Diagnosis-only mode does not execute project code."
TARGETED_LIMIT = "A passing targeted test does not show that the rest of the project is free of regressions."
SUITE_LIMIT = "A passing test suite does not prove the bug is completely fixed."


def isolation_notes(mode: str) -> list[str]:
    if mode == "docker":
        notes = [DOCKER_LIMIT, "The image must already contain pytest. The tool does not install packages."]
    elif mode == "workspace":
        notes = [NOT_A_SANDBOX]
        if os.name == "nt":
            notes.append("CPU and memory caps are not enforced for workspace mode on Windows.")
    else:
        notes = [DIAGNOSIS_ONLY]
    notes.append(TARGETED_LIMIT)
    notes.append(SUITE_LIMIT)
    return notes
