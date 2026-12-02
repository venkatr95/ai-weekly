"""Traceback and pytest output parsing."""

from pathlib import Path

from ai_error_explainer.failures.failure_normalizer import failures_from_output
from ai_error_explainer.failures.traceback_parser import parse_counts, parse_failures
from tests.conftest import EXAMPLES

DISCOUNT = (EXAMPLES / "discount_bug" / "failure.txt").read_text(encoding="utf-8")


def test_discount_failure_file_parses_both_tests() -> None:
    parsed = parse_failures(DISCOUNT)
    assert len(parsed) == 2
    assert parsed[0].nodeid == "tests/test_discount.py::test_calculate_discount"
    assert parsed[1].nodeid == "tests/test_discount.py::test_zero_discount_keeps_the_price"
    assert parsed[0].__dict__["related_nodeids"] == [
        "tests/test_discount.py::test_zero_discount_keeps_the_price"
    ]
    assert parsed[0].assertion_actual == "20.0"
    assert parsed[0].assertion_expected == "80"
    assert parsed[0].exception_type == "AssertionError"
    assert parsed[0].file_path.replace("\\", "/").endswith("tests/test_discount.py")
    failure = failures_from_output(DISCOUNT)[0]
    assert "\\" not in (failure.file_path or "")
    assert failure.stack_frames
    assert "\\" not in (failure.stack_frames[0].file_path or "")


def test_normalizer_copies_related_nodeids() -> None:
    failures = failures_from_output(DISCOUNT, exit_code=1)
    assert failures[0].related_nodeids == ["tests/test_discount.py::test_zero_discount_keeps_the_price"]
    assert failures[0].category.value == "assertion"
    assert failures[1].related_nodeids == []


def test_assertion_error_prefix_is_parsed() -> None:
    text = "\n".join(
        [
            "_________________________ test_grade_pass __________________________",
            "tests/test_grading.py:5: in test_grade_pass",
            "    assert grade(80) == \"pass\"",
            "E   AssertionError: assert 'fail' == 'pass'",
            "=========================== short test summary info ===========================",
            "FAILED tests/test_grading.py::test_grade_pass - AssertionError: assert 'fail' == 'pass'",
        ]
    )
    failure = failures_from_output(text)[0]
    assert failure.exception_type == "AssertionError"
    assert failure.assertion_actual == "'fail'"
    assert failure.assertion_expected == "'pass'"
    assert failure.nodeid == "tests/test_grading.py::test_grade_pass"


def test_python_traceback_frames() -> None:
    text = "\n".join(
        [
            "Traceback (most recent call last):",
            '  File "app.py", line 3, in run',
            "    return value[0]",
            "IndexError: list index out of range",
        ]
    )
    failure = failures_from_output(text, exit_code=1)[0]
    assert failure.exception_type == "IndexError"
    assert failure.stack_frames[0].file_path == "app.py"
    assert failure.stack_frames[0].line_number == 3
    assert failure.stack_frames[0].function == "run"
    assert failure.category.value == "runtime"


def test_counts_and_exit_five_wording() -> None:
    counts = parse_counts("2 failed, 1 passed, 1 skipped, 1 error in 0.2s")
    assert counts == {"passed": 1, "failed": 2, "skipped": 1, "errors": 1}


def test_pytest_q_location_line_is_a_frame() -> None:
    text = "\n".join(
        [
            "___________________________ test_calculate_discount ___________________________",
            "",
            "    def test_calculate_discount():",
            ">       assert calculate_discount(100, 20) == 80",
            "E       assert 20.0 == 80",
            "E        +  where 20.0 = calculate_discount(100, 20)",
            "",
            r"tests\test_discount.py:5: AssertionError",
            "=========================== short test summary info ===========================",
            "FAILED tests/test_discount.py::test_calculate_discount - assert 20.0 == 80",
        ]
    )
    failure = failures_from_output(text)[0]
    assert failure.stack_frames[0].file_path == "tests/test_discount.py"
    assert failure.stack_frames[0].line_number == 5
    assert failure.stack_frames[0].code == "assert calculate_discount(100, 20) == 80"
    assert failure.exception_type == "AssertionError"


def test_windows_pytest_frame_keeps_the_drive() -> None:
    text = "\n".join(
        [
            "___________________________ test_calculate_discount ___________________________",
            r"D:\work\tests\test_discount.py:5: in test_calculate_discount",
            "    assert calculate_discount(100, 20) == 80",
            "E   assert 20.0 == 80",
            "=========================== short test summary info ===========================",
            "FAILED tests/test_discount.py::test_calculate_discount - assert 20.0 == 80",
        ]
    )
    failure = failures_from_output(text)[0]
    assert failure.stack_frames[0].file_path == "D:/work/tests/test_discount.py"
    assert failure.line_number == 5


def test_plain_text_without_a_traceback_is_kept() -> None:
    text = (EXAMPLES / "fixtures" / "unknown_failure" / "failure.txt").read_text(encoding="utf-8")
    failure = failures_from_output(text)[0]
    assert failure.nodeid is None
    assert "remote worker" in failure.message
    assert failure.category.value == "unknown"
    assert isinstance(Path(text), Path)
