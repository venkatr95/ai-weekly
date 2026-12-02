"""Choose the pytest commands that rerun the failure and its neighbors."""

from __future__ import annotations


def targeted_command(nodeid: str | None, fallback: str | None) -> str | None:
    if nodeid:
        return f"pytest {nodeid} -q --tb=short"
    return fallback


def regression_command(nodeid: str | None) -> str | None:
    if not nodeid or "::" not in nodeid:
        return None
    file_part, _, name = nodeid.partition("::")
    test_name = name.split("::")[-1]
    if not file_part or not test_name:
        return None
    return f'pytest {file_part} -q --tb=line -k "not {test_name}"'


def full_command() -> str:
    return "pytest -q --tb=line"
