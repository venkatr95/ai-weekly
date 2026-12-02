"""Failure categories are hints, not root causes."""

from ai_error_explainer.failures.failure_classifier import classify_failure
from ai_error_explainer.schemas.failure import Failure


def _failure(message: str, exception: str | None = None) -> Failure:
    return Failure(message=message, exception_type=exception)


def test_categories() -> None:
    cases = [
        (_failure("assert 1 == 2", "AssertionError"), "assertion"),
        (_failure("Failed: DID NOT RAISE <class 'ValueError'>", "Failed"), "assertion"),
        (_failure("a coroutine was expected, got 4", "ValueError"), "async"),
        (_failure("No module named 'math'", "ModuleNotFoundError"), "import"),
        (_failure("No module named 'definitely_missing_pkg_aee'", "ModuleNotFoundError"), "dependency"),
        (_failure("circular import while loading app", "ImportError"), "import"),
        (_failure("name 'math' is not defined. Did you forget to import 'math'?", "NameError"), "import"),
        (_failure("KeyError: 'user'", "KeyError"), "data"),
        (_failure("config file missing: settings.env", "FileNotFoundError"), "configuration"),
        (_failure("python version 3.8 is too old"), "environment"),
        (_failure("unsupported operand", "TypeError"), "runtime"),
        (_failure("the remote worker disconnected"), "unknown"),
    ]
    for failure, expected in cases:
        assert classify_failure(failure, local_modules={"catalog"}).value == expected


def test_local_module_is_an_import_error_not_a_dependency() -> None:
    failure = _failure("No module named 'catalog'", "ModuleNotFoundError")
    assert classify_failure(failure, local_modules={"catalog"}).value == "import"
