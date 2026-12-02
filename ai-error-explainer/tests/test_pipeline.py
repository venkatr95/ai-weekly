"""Diagnosis sessions, the original tree, and the CLI."""

import hashlib
from pathlib import Path

from ai_error_explainer.errors import ExecutionRefused
from ai_error_explainer.execution.resource_limits import NOT_A_SANDBOX, NOT_EXECUTED
from ai_error_explainer.pipeline import (
    apply_patch,
    diagnose,
    discard_session,
    inspect_project,
    propose_fix,
    verify_session,
)
from ai_error_explainer.reporting.markdown_report import render_markdown
from ai_error_explainer.schemas.diagnosis import CauseStatus
from ai_error_explainer.schemas.execution import TestStatus
from tests.conftest import EXAMPLES, ROOT

import pytest

DISCOUNT = EXAMPLES / "discount_bug"


def _hash_tree(root: Path) -> dict[str, str]:
    hashes = {}
    for path in root.rglob("*.py"):
        if "__pycache__" in path.parts:
            continue
        hashes[path.relative_to(root).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    return hashes


def test_inspect_lists_the_discount_project() -> None:
    text = inspect_project(DISCOUNT)
    assert "discount.py" in text
    assert "tests/test_discount.py" in text
    assert "pytest" in text


def test_diagnosis_only_does_not_claim_a_pass(tmp_path: Path) -> None:
    before = _hash_tree(DISCOUNT)
    report = diagnose(
        DISCOUNT,
        traceback_path=DISCOUNT / "failure.txt",
        test_command="pytest tests/test_discount.py -q",
        execution="none",
        session_dir=tmp_path,
    )
    rendered = render_markdown(report)
    assert report.diagnosis.status != CauseStatus.confirmed
    assert report.verified is False
    assert report.proposed_patch is not None
    assert "price -" in report.proposed_patch.unified_diff
    assert report.baseline_results[0].status == TestStatus.not_run
    assert "PASSED " not in rendered
    assert NOT_EXECUTED in report.limitations
    assert _hash_tree(DISCOUNT) == before


def test_refuses_a_test_command_without_an_execution_mode(tmp_path: Path) -> None:
    with pytest.raises(ExecutionRefused):
        diagnose(
            DISCOUNT,
            test_command="pytest tests/test_discount.py -q",
            execution="none",
            session_dir=tmp_path,
        )


def test_workspace_run_confirms_the_discount_fix_without_editing_the_original(tmp_path: Path) -> None:
    before = (DISCOUNT / "discount.py").read_bytes()
    report = diagnose(
        DISCOUNT,
        test_command="pytest tests/test_discount.py -q",
        execution="workspace",
        auto_apply=True,
        session_dir=tmp_path,
        timeout=30,
    )
    assert (DISCOUNT / "discount.py").read_bytes() == before
    assert "return price * discount / 100" in (DISCOUNT / "discount.py").read_text(encoding="utf-8")
    assert report.verified is True
    assert report.diagnosis.status == CauseStatus.confirmed
    assert report.proposed_patch is not None
    assert report.proposed_patch.applied is True
    assert "price -" in report.proposed_patch.unified_diff
    targeted = next(item for item in report.verification_results if item.stage == "targeted")
    regression = next(item for item in report.verification_results if item.stage == "regression")
    assert targeted.status == TestStatus.passed and targeted.exit_code == 0
    assert regression.status == TestStatus.passed and regression.exit_code == 0
    assert report.baseline_results[0].status == TestStatus.failed
    rendered = render_markdown(report)
    assert "PASSED " in rendered
    assert NOT_A_SANDBOX in rendered
    assert "discount amount" in report.diagnosis.root_cause


def test_apply_and_verify_are_separate_from_diagnosis(tmp_path: Path) -> None:
    diagnosed = diagnose(
        DISCOUNT,
        traceback_path=DISCOUNT / "failure.txt",
        execution="none",
        session_dir=tmp_path,
    )
    assert diagnosed.patch_status == "proposed"
    proposed = propose_fix(diagnosed.session_id, session_dir=tmp_path)
    assert proposed.verified is False
    assert proposed.diagnosis.status != CauseStatus.confirmed
    applied = apply_patch(diagnosed.session_id, session_dir=tmp_path)
    assert applied.patch_status == "applied"
    assert applied.verified is False
    verified = verify_session(
        diagnosed.session_id,
        scope="regression",
        execution="workspace",
        session_dir=tmp_path,
    )
    assert verified.verified is True
    assert verified.diagnosis.status == CauseStatus.confirmed
    discarded = discard_session(diagnosed.session_id, session_dir=tmp_path)
    assert discarded.verified is False
    assert discarded.diagnosis.status == CauseStatus.likely
    assert discarded.patch_status == "proposed"


def test_cli_inspect_and_diagnose(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    from ai_error_explainer.cli import main

    assert main(["inspect", "--project", str(DISCOUNT)]) == 0
    assert "discount.py" in capsys.readouterr().out

    code = main(
        [
            "diagnose",
            "--project",
            str(DISCOUNT),
            "--traceback",
            str(DISCOUNT / "failure.txt"),
            "--execution",
            "none",
            "--session-dir",
            str(tmp_path),
            "--format",
            "json",
        ]
    )
    assert code == 0
    payload = capsys.readouterr().out
    assert '"verified": false' in payload
    assert "PASSED" not in payload

    refused = main(
        [
            "diagnose",
            "--project",
            str(DISCOUNT),
            "--test-command",
            "pytest tests/test_discount.py -q",
            "--session-dir",
            str(tmp_path / "refused"),
        ]
    )
    assert refused == 2
    assert "Refusing" in capsys.readouterr().err


def test_cli_module_path_contains_the_package() -> None:
    assert (ROOT / "cli.py").is_file()
    assert (ROOT / "ai_error_explainer.py").is_file()
