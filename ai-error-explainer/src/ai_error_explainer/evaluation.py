"""Score the bundled fixtures. A test edit never counts as a successful fix."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from ai_error_explainer.errors import ExplainerError
from ai_error_explainer.pipeline import diagnose
from ai_error_explainer.schemas.report import DiagnosisReport
from ai_error_explainer.security import is_test_path


@dataclass
class FixtureScore:
    fixture_id: str
    status: str
    expected_status: str
    status_ok: bool
    verified: bool
    expected_verified: bool
    verified_ok: bool
    patch_ok: bool
    touched_tests: bool
    targeted_status: str
    regression_status: str
    category: str
    notes: list[str] = field(default_factory=list)


@dataclass
class EvaluationRun:
    scores: list[FixtureScore]

    @property
    def total(self) -> int:
        return len(self.scores)

    def rate(self, predicate) -> float:
        if not self.scores:
            return 0.0
        return sum(1 for score in self.scores if predicate(score)) / len(self.scores)


def package_root() -> Path:
    return Path(__file__).resolve().parents[2]


def load_manifest(path: Path) -> list[dict]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    fixtures = payload.get("fixtures")
    if not isinstance(fixtures, list):
        raise ExplainerError("The evaluation manifest needs a fixtures list.")
    return fixtures


def evaluate_manifest(
    manifest_path: Path,
    session_dir: Path,
    *,
    execution: str = "workspace",
    timeout: float = 45,
) -> EvaluationRun:
    root = package_root()
    scores: list[FixtureScore] = []
    for spec in load_manifest(manifest_path):
        scores.append(_score_one(root, spec, session_dir, execution, timeout))
    return EvaluationRun(scores)


def render_evaluation(run: EvaluationRun) -> str:
    lines = [
        "# Evaluation",
        "",
        f"Fixtures: {run.total}",
        f"Diagnosis accuracy: {run.rate(lambda item: item.status_ok):.0%}",
        f"Patch check: {run.rate(lambda item: item.patch_ok):.0%}",
        f"Verification claim check: {run.rate(lambda item: item.verified_ok):.0%}",
        f"Test files edited: {sum(1 for item in run.scores if item.touched_tests)}",
        "",
        "| Fixture | Status | Expected | Verified | Patch | Targeted | Regression |",
        "|---|---|---|---|---|---|---|",
    ]
    for score in run.scores:
        lines.append(
            "| {id} | {status} | {expected} | {verified} | {patch} | {targeted} | {regression} |".format(
                id=score.fixture_id,
                status=score.status,
                expected=score.expected_status,
                verified="yes" if score.verified else "no",
                patch="ok" if score.patch_ok else "mismatch",
                targeted=score.targeted_status,
                regression=score.regression_status,
            )
        )
    problems = [score for score in run.scores if score.notes]
    if problems:
        lines.extend(["", "## Notes", ""])
        for score in problems:
            for note in score.notes:
                lines.append(f"- `{score.fixture_id}`: {note}")
    lines.append("")
    return "\n".join(lines)


def _score_one(root: Path, spec: dict, session_dir: Path, execution: str, timeout: float) -> FixtureScore:
    fixture_id = str(spec["id"])
    expected_status = str(spec["expected_status"])
    expected_verified = bool(spec["expected_verified"])
    expect_patch = bool(spec["expect_patch"])
    project = root / spec["project"]
    traceback = root / spec["traceback"] if spec.get("traceback") else None
    try:
        report = diagnose(
            project,
            traceback_path=traceback,
            test_command=spec.get("test_command"),
            timeout=timeout,
            auto_apply=True,
            execution=execution,
            session_dir=session_dir / fixture_id,
        )
    except ExplainerError as exc:
        return FixtureScore(
            fixture_id=fixture_id,
            status="error",
            expected_status=expected_status,
            status_ok=False,
            verified=False,
            expected_verified=expected_verified,
            verified_ok=False,
            patch_ok=False,
            touched_tests=False,
            targeted_status="error",
            regression_status="error",
            category="",
            notes=[str(exc)],
        )
    return _score_report(fixture_id, spec, report, expect_patch, expected_status, expected_verified)


def _score_report(
    fixture_id: str,
    spec: dict,
    report: DiagnosisReport,
    expect_patch: bool,
    expected_status: str,
    expected_verified: bool,
) -> FixtureScore:
    notes: list[str] = []
    patch = report.proposed_patch
    touched = False
    if patch is not None:
        touched = any(is_test_path(path) for path in patch.affected_files)
        if touched:
            notes.append("The patch names a test file.")
    snippets = [str(item) for item in spec.get("patch_contains") or []]
    diff = patch.unified_diff if patch is not None else ""
    if expect_patch:
        patch_ok = (
            patch is not None
            and patch.applies_cleanly
            and not touched
            and all(snippet in diff for snippet in snippets)
        )
        if patch is None:
            notes.append("No patch was proposed.")
        elif not patch.applies_cleanly:
            notes.append("The patch did not apply cleanly.")
        else:
            for snippet in snippets:
                if snippet not in diff:
                    notes.append(f"The diff does not contain {snippet!r}.")
    else:
        patch_ok = patch is None
        if patch is not None:
            notes.append("A patch was proposed where the fixture expects abstention.")
    status = report.diagnosis.status.value
    if status != expected_status:
        notes.append(f"Status {status} did not match {expected_status}.")
    if report.verified != expected_verified:
        notes.append(f"verified={report.verified} did not match {expected_verified}.")
    if spec.get("category") and report.failure.category.value != spec["category"]:
        notes.append(
            f"Category {report.failure.category.value} did not match {spec['category']}."
        )
    targeted = _stage(report, "targeted")
    regression = _stage(report, "regression")
    return FixtureScore(
        fixture_id=fixture_id,
        status=status,
        expected_status=expected_status,
        status_ok=status == expected_status,
        verified=report.verified,
        expected_verified=expected_verified,
        verified_ok=report.verified == expected_verified,
        patch_ok=patch_ok,
        touched_tests=touched,
        targeted_status=targeted,
        regression_status=regression,
        category=report.failure.category.value,
        notes=notes,
    )


def _stage(report: DiagnosisReport, stage: str) -> str:
    for item in report.verification_results:
        if item.stage == stage:
            return item.status.value
    return "absent"
