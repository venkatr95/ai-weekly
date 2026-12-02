"""Classify a failure so the investigation can start in the right place.

The category is a hint. It is not the root cause.
"""

from __future__ import annotations

import re
import sys

from ai_error_explainer.schemas.failure import Failure, FailureCategory

_RUNTIME = {
    "TypeError",
    "AttributeError",
    "IndexError",
    "NameError",
    "ValueError",
    "ZeroDivisionError",
    "RecursionError",
    "OverflowError",
    "UnboundLocalError",
    "RuntimeError",
    "StopIteration",
    "NotImplementedError",
}
_ASYNC = re.compile(r"coroutine|await|event loop|asyncio", re.IGNORECASE)
_MODULE = re.compile(r"No module named ['\"]([^'\"]+)['\"]")


def classify_failure(failure: Failure, local_modules: set[str] | None = None) -> FailureCategory:
    message = failure.message or ""
    exception = (failure.exception_type or "").split(".")[-1]
    local = local_modules or set()
    if _ASYNC.search(message):
        return FailureCategory.async_issue
    if exception in {"AssertionError", "Failed"} or message.startswith("assert ") or "DID NOT RAISE" in message:
        return FailureCategory.assertion
    if exception in {"ImportError", "ModuleNotFoundError"}:
        return _classify_import(message, local)
    if exception == "NameError" and ("forget to import" in message or "is not defined" in message):
        match = re.search(r"name '([^']+)' is not defined", message)
        if match and _is_stdlib(match.group(1)):
            return FailureCategory.import_error
    if exception == "KeyError":
        return FailureCategory.data
    if exception == "FileNotFoundError":
        if "config" in message.lower() or ".env" in message.lower():
            return FailureCategory.configuration
        return FailureCategory.data
    if "python version" in message.lower() or "sys.version" in message.lower():
        return FailureCategory.environment
    if exception in _RUNTIME:
        return FailureCategory.runtime
    if exception == "SyntaxError" or exception == "IndentationError":
        return FailureCategory.runtime
    if message.strip():
        return FailureCategory.unknown
    return FailureCategory.unknown


def _classify_import(message: str, local_modules: set[str]) -> FailureCategory:
    match = _MODULE.search(message)
    name = match.group(1).split(".")[0] if match else ""
    if name and (name in local_modules or _is_stdlib(name)):
        return FailureCategory.import_error
    if "circular import" in message.lower():
        return FailureCategory.import_error
    if name:
        return FailureCategory.dependency
    return FailureCategory.import_error


def _is_stdlib(name: str) -> bool:
    return name in sys.stdlib_module_names
