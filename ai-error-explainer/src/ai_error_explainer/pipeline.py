"""Connect inspection, diagnosis, an isolated patch, and real test results."""

from __future__ import annotations

import os
import uuid
from datetime import datetime, timezone
from pathlib import Path

from ai_error_explainer.analysis.root_cause_analyzer import analyze_failure
from ai_error_explainer.analysis.symbol_index import module_names
from ai_error_explainer.config import Settings
from ai_error_explainer.errors import ExecutionRefused, ExplainerError, PatchError
from ai_error_explainer.execution.resource_limits import (
    NOT_EXECUTED,
    isolation_notes,
)
from ai_error_explainer.execution.sandbox_manager import require_docker
from ai_error_explainer.execution.test_runner import not_run, run_test_command
from ai_error_explainer.execution.workspace_manager import apply_diff, copy_project, discard_tree
from ai_error_explainer.failures.failure_normalizer import failures_from_output
from ai_error_explainer.patches.diff_validator import validate_diff
from ai_error_explainer.patches.patch_generator import patch_from_edit
from ai_error_explainer.patches.patch_reviewer import review_notes
from ai_error_explainer.project.project_metadata import build_metadata, hash_python_files, runtime_versions
from ai_error_explainer.project.scanner import ProjectIndex, scan_project
from ai_error_explainer.providers import refine_prose
from ai_error_explainer.schemas.diagnosis import CauseStatus, Diagnosis
from ai_error_explainer.schemas.execution import EnvironmentInfo, TestExecutionResult, TestStatus
from ai_error_explainer.schemas.failure import Failure, FailureCategory
from ai_error_explainer.schemas.report import DiagnosisReport
from ai_error_explainer.storage.session_store import SessionData, SessionStore
from ai_error_explainer.verification.regression_analyzer import targeted_command
from ai_error_explainer.verification.result_classifier import promote_status, verification_scope
from ai_error_explainer.verification.test_verifier import verify

_APPLIED = ".ai-error-explainer-applied"


def inspect_project(project: Path, max_files: int = 200) -> str:
    index = scan_project(project, max_files=max_files)
    meta = build_metadata(index)
    lines = [
        f"# Project {index.root}",
        "",
        f"Test framework: {meta.test_framework or 'not detected'}",
        f"Python files: {len(meta.python_files)}",
        f"Test files: {len(meta.test_files)}",
        f"Dependency files: {', '.join(meta.dependency_files) or 'none'}",
        f"Declared dependencies: {', '.join(meta.dependencies) or 'none'}",
        f"Revision: {meta.revision or 'not a git root'}",
    ]
    if index.truncated:
        lines.append(f"The file index stopped at {max_files} files.")
    lines.extend(["", "## Python files", ""])
    lines.extend(f"- `{path}`" for path in meta.python_files)
    return "\n".join(lines) + "\n"


def diagnose(
    project: Path,
    *,
    traceback_path: Path | None = None,
    traceback_text: str | None = None,
    test_command: str | None = None,
    test_target: str | None = None,
    timeout: float = 30,
    max_files: int = 200,
    auto_apply: bool = False,
    no_patch: bool = False,
    execution: str = "none",
    settings: Settings | None = None,
    session_dir: Path | None = None,
    transport=None,
) -> DiagnosisReport:
    if execution not in {"none", "workspace", "docker"}:
        raise ExplainerError("--execution must be none, workspace, or docker.")
    if timeout <= 0:
        raise ExplainerError("--timeout must be greater than zero.")
    settings = settings or Settings()
    index = scan_project(project, max_files=max_files)
    original_hashes = hash_python_files(index.root, index.python_files)
    command = _command(test_command, test_target)
    pasted = _read_traceback(traceback_path, traceback_text)
    if command and execution == "none":
        if pasted is None:
            raise ExecutionRefused(
                "Refusing to run a test command without --execution workspace or --execution docker. "
                "Pass --traceback for a diagnosis that does not execute the project."
            )
        command_for_run = None
    else:
        command_for_run = command
    if execution == "docker" and command_for_run:
        require_docker()

    session_id = _new_session_id()
    store = SessionStore(session_dir or default_session_dir())
    workspace = _prepare_workspace(store, session_id, index.root, execution, auto_apply)
    modules = module_names(index.python_files, index.root)
    baseline, failure, reproduced_pass = _capture(
        index, pasted, command_for_run, execution, timeout, workspace, modules
    )
    limitations = list(isolation_notes(execution))
    if index.truncated:
        limitations.append(f"Project inspection stopped after {max_files} files.")
    if command and execution == "none":
        limitations.append("A test command was supplied and was not executed.")
    commands = [baseline.command] if baseline.status != TestStatus.not_run else []

    if reproduced_pass:
        diagnosis = _not_reproduced(failure)
        edits = []
        patch = None
        verification: list[TestExecutionResult] = []
        family = None
    else:
        analysis = analyze_failure(index, failure)
        diagnosis, patch_rationale, provider_limits, provider_risks = refine_prose(
            settings, analysis.diagnosis, analysis.edits[0].rationale if analysis.edits else None, transport
        )
        limitations.extend(provider_limits)
        family = analysis.edits[0].family if analysis.edits else None
        patch = None
        if not no_patch and analysis.edits and analysis.relative_path:
            patch = patch_from_edit(analysis.edits[0], analysis.relative_path, analysis.before)
            sources = {analysis.relative_path: analysis.before}
            validation = validate_diff(patch.unified_diff, index.root, sources)
            patch.applies_cleanly = validation.ok
            patch.risks.extend(review_notes(patch.unified_diff))
            if patch_rationale:
                patch.rationale = patch_rationale
            for risk in provider_risks:
                if risk not in patch.risks:
                    patch.risks.append(risk)
            if not validation.ok:
                diagnosis.unresolved_questions.append("The diff did not apply: " + " ".join(validation.reasons))
                patch = None
        verification = []
        applied = False
        if patch is not None and auto_apply:
            if workspace is None:
                workspace = _prepare_workspace(store, session_id, index.root, "workspace", True)
            try:
                apply_diff(workspace, patch.unified_diff)
                (workspace / _APPLIED).write_text(patch.patch_hash, encoding="utf-8")
                patch.applied = True
                applied = True
            except PatchError as exc:
                diagnosis.unresolved_questions.append(str(exc))
                patch.applies_cleanly = False
                patch.applied = False
        if applied and execution in {"workspace", "docker"} and workspace is not None:
            verification = verify(
                workspace,
                execution=execution,
                timeout=timeout,
                nodeid=failure.nodeid,
                fallback_command=command_for_run,
                scope="regression",
                patch_applied=True,
            )
            commands.extend(item.command for item in verification if item.status != TestStatus.not_run)
        elif patch is not None:
            verification = [
                not_run(
                    failure.nodeid or command or "pytest",
                    "targeted",
                    "The patch was not executed." if not applied else NOT_EXECUTED,
                )
            ]
        if not applied:
            family_for_status = family
            alternatives = diagnosis.alternative_hypotheses
            # Keep the pre-verification status. promote_status treats not_run as unchanged.
            diagnosis.status = promote_status(diagnosis.status, family_for_status, verification, alternatives)
        else:
            diagnosis.status = promote_status(
                diagnosis.status, family, verification, diagnosis.alternative_hypotheses
            )
        diagnosis.confidence = diagnosis.status.value

    executed = [item for item in [baseline, *verification] if item.status != TestStatus.not_run]
    if not executed and NOT_EXECUTED not in limitations:
        limitations.append(NOT_EXECUTED)
    verified = diagnosis.status == CauseStatus.confirmed
    if hash_python_files(index.root, index.python_files) != original_hashes:
        limitations.append("The original project files changed while the tool was running.")
        verified = False
        if diagnosis.status == CauseStatus.confirmed:
            diagnosis.status = CauseStatus.likely
            diagnosis.confidence = diagnosis.status.value
    patch_status = "not_proposed"
    if patch is not None:
        patch_status = "applied" if patch.applied else "proposed"
    report = DiagnosisReport(
        session_id=session_id,
        project_path=str(index.root),
        created_at=_now(),
        failure=failure,
        diagnosis=diagnosis,
        proposed_patch=patch,
        baseline_results=[baseline],
        verification_results=verification,
        verification_scope=verification_scope(verification),
        limitations=_unique(limitations),
        project=build_metadata(index),
        environment=_environment(execution, settings),
        patch_status=patch_status,
        verified=verified,
        commands=commands,
    )
    store.save(
        SessionData(
            session_id=session_id,
            project_path=str(index.root),
            test_command=command,
            timeout=timeout,
            execution=execution,
            provider=settings.provider,
            model=settings.xai_model,
            max_files=max_files,
            patch_applied=bool(patch and patch.applied),
            workspace=str(workspace) if workspace else None,
            nodeid=failure.nodeid,
            report=report,
        )
    )
    return report


def propose_fix(session_id: str, session_dir: Path | None = None, settings: Settings | None = None) -> DiagnosisReport:
    store = SessionStore(session_dir or default_session_dir())
    data = store.load(session_id)
    if data.patch_applied:
        raise ExplainerError("This session already has an applied patch. Discard the workspace to propose another.")
    settings = settings or Settings(provider=data.provider if data.provider in {"heuristic", "xai"} else "heuristic")
    index = scan_project(Path(data.project_path), max_files=data.max_files)
    analysis = analyze_failure(index, data.report.failure)
    diagnosis, rationale, limits, provider_risks = refine_prose(
        settings, analysis.diagnosis, analysis.edits[0].rationale if analysis.edits else None
    )
    patch = None
    if analysis.edits and analysis.relative_path:
        patch = patch_from_edit(analysis.edits[0], analysis.relative_path, analysis.before)
        validation = validate_diff(patch.unified_diff, index.root, {analysis.relative_path: analysis.before})
        patch.applies_cleanly = validation.ok
        patch.risks.extend(review_notes(patch.unified_diff))
        if rationale:
            patch.rationale = rationale
        for risk in provider_risks:
            if risk not in patch.risks:
                patch.risks.append(risk)
        if not validation.ok:
            diagnosis.unresolved_questions.append("The diff did not apply: " + " ".join(validation.reasons))
            patch = None
    diagnosis.status = CauseStatus.likely if diagnosis.status == CauseStatus.confirmed else diagnosis.status
    diagnosis.confidence = diagnosis.status.value
    report = data.report.model_copy(
        update={
            "diagnosis": diagnosis,
            "proposed_patch": patch,
            "patch_status": "proposed" if patch else "not_proposed",
            "verified": False,
            "verification_results": [
                not_run(data.nodeid or data.test_command or "pytest", "targeted", "The new patch has not been executed.")
            ],
            "verification_scope": "none",
            "limitations": _unique(list(data.report.limitations) + limits + [NOT_EXECUTED]),
        }
    )
    data.report = report
    data.patch_applied = False
    store.save(data)
    return report


def apply_patch(session_id: str, session_dir: Path | None = None) -> DiagnosisReport:
    store = SessionStore(session_dir or default_session_dir())
    data = store.load(session_id)
    patch = data.report.proposed_patch
    if patch is None or not patch.unified_diff.strip():
        raise ExplainerError("This session has no patch to apply.")
    if not patch.applies_cleanly:
        raise PatchError("The stored patch is marked as not applying cleanly.")
    workspace = _ensure_workspace(store, data)
    marker = workspace / _APPLIED
    if not marker.is_file() or marker.read_text(encoding="utf-8").strip() != patch.patch_hash:
        apply_diff(workspace, patch.unified_diff)
        marker.write_text(patch.patch_hash, encoding="utf-8")
    patch.applied = True
    report = data.report.model_copy(
        update={
            "proposed_patch": patch,
            "patch_status": "applied",
            "verified": False,
        }
    )
    if report.diagnosis.status == CauseStatus.confirmed:
        diagnosis = report.diagnosis.model_copy(
            update={"status": CauseStatus.likely, "confidence": CauseStatus.likely.value}
        )
        report = report.model_copy(update={"diagnosis": diagnosis})
    data.report = report
    data.patch_applied = True
    data.workspace = str(workspace)
    store.save(data)
    return report


def verify_session(
    session_id: str,
    *,
    scope: str = "targeted",
    execution: str | None = None,
    session_dir: Path | None = None,
) -> DiagnosisReport:
    if scope not in {"targeted", "regression", "full"}:
        raise ExplainerError("--scope must be targeted, regression, or full.")
    store = SessionStore(session_dir or default_session_dir())
    data = store.load(session_id)
    mode = execution or data.execution
    if mode not in {"workspace", "docker"}:
        raise ExecutionRefused(
            "Refusing to run tests without --execution workspace or --execution docker."
        )
    if mode == "docker":
        require_docker()
    workspace = _ensure_workspace(store, data)
    if data.patch_applied:
        marker = workspace / _APPLIED
        patch = data.report.proposed_patch
        if patch and (not marker.is_file() or marker.read_text(encoding="utf-8").strip() != patch.patch_hash):
            apply_diff(workspace, patch.unified_diff)
            marker.write_text(patch.patch_hash, encoding="utf-8")
    results = verify(
        workspace,
        execution=mode,
        timeout=data.timeout,
        nodeid=data.nodeid or data.report.failure.nodeid,
        fallback_command=data.test_command,
        scope=scope,
        patch_applied=data.patch_applied,
    )
    family = _family_from_patch(data.report)
    status = promote_status(
        data.report.diagnosis.status if data.report.diagnosis.status != CauseStatus.confirmed else CauseStatus.likely,
        family,
        results,
        data.report.diagnosis.alternative_hypotheses,
    )
    diagnosis = data.report.diagnosis.model_copy(update={"status": status, "confidence": status.value})
    verified = status == CauseStatus.confirmed
    limitations = [item for item in data.report.limitations if item != NOT_EXECUTED]
    if not verified and NOT_EXECUTED not in limitations and any(item.status == TestStatus.not_run for item in results):
        limitations.append(NOT_EXECUTED)
    report = data.report.model_copy(
        update={
            "diagnosis": diagnosis,
            "verification_results": results,
            "verification_scope": verification_scope(results),
            "verified": verified,
            "limitations": _unique(limitations),
            "commands": _unique(data.report.commands + [item.command for item in results if item.status != TestStatus.not_run]),
        }
    )
    data.report = report
    data.execution = mode
    data.workspace = str(workspace)
    store.save(data)
    return report


def discard_session(session_id: str, session_dir: Path | None = None) -> DiagnosisReport:
    store = SessionStore(session_dir or default_session_dir())
    data = store.load(session_id)
    if data.workspace:
        discard_tree(Path(data.workspace))
    patch = data.report.proposed_patch
    if patch is not None:
        patch.applied = False
    diagnosis = data.report.diagnosis
    if diagnosis.status == CauseStatus.confirmed:
        diagnosis = diagnosis.model_copy(update={"status": CauseStatus.likely, "confidence": "likely"})
    report = data.report.model_copy(
        update={
            "proposed_patch": patch,
            "patch_status": "proposed" if patch else data.report.patch_status,
            "verified": False,
            "diagnosis": diagnosis,
            "verification_results": [
                not_run(data.nodeid or "pytest", "targeted", "The isolated workspace was discarded.")
            ],
            "verification_scope": "none",
        }
    )
    data.report = report
    data.patch_applied = False
    data.workspace = None
    store.save(data)
    return report


def load_session(session_id: str, session_dir: Path | None = None) -> SessionData:
    return SessionStore(session_dir or default_session_dir()).load(session_id)


def default_session_dir() -> Path:
    return Path.home() / ".ai-error-explainer" / "sessions"


def _capture(index, pasted, command, execution, timeout, workspace, modules):
    if execution in {"workspace", "docker"} and workspace is not None:
        run_command = command
        if run_command is None and pasted:
            preview = failures_from_output(pasted, local_modules=modules)[0]
            run_command = targeted_command(preview.nodeid, None)
        if run_command is None:
            if pasted:
                failure = failures_from_output(pasted, local_modules=modules)[0]
                return (
                    not_run("pytest", "baseline", "The failure did not identify a test command to run."),
                    failure,
                    False,
                )
            raise ExplainerError("The workspace was not created, so the test command was not run.")
        baseline = run_test_command(run_command, workspace, timeout, stage="baseline", execution=execution)
        text = "\n".join(part for part in (baseline.stdout, baseline.stderr) if part)
        if baseline.status == TestStatus.passed:
            failure = Failure(
                message="The test command exited 0.",
                exit_code=baseline.exit_code,
                stdout=baseline.stdout,
                stderr=baseline.stderr,
                raw_output=text,
                category=FailureCategory.unknown,
            )
            return baseline, failure, True
        if text.strip():
            failure = failures_from_output(
                text,
                exit_code=baseline.exit_code,
                stdout=baseline.stdout,
                stderr=baseline.stderr,
                local_modules=modules,
            )[0]
            if pasted and not failure.raw_output:
                failure.raw_output = pasted
            return baseline, failure, False
        if pasted:
            failure = failures_from_output(pasted, exit_code=baseline.exit_code, local_modules=modules)[0]
            return baseline, failure, False
        failure = Failure(
            message=baseline.note or "The test command produced no output.",
            exit_code=baseline.exit_code,
            stdout=baseline.stdout,
            stderr=baseline.stderr,
            category=FailureCategory.unknown,
            raw_output=text,
        )
        return baseline, failure, False
    if pasted:
        failure = failures_from_output(pasted, local_modules=modules)[0]
        note = "Diagnosis-only mode did not execute the project."
        if command is None and failure.nodeid:
            note = "Pass --execution workspace to reproduce this test. It was not run."
        return not_run(command or failure.nodeid or "pytest", "baseline", note), failure, False
    if command and execution in {"workspace", "docker"}:
        raise ExplainerError("The workspace was not created, so the test command was not run.")
    raise ExplainerError(
        "Provide --traceback, or provide --test-command with --execution workspace or --execution docker."
    )


def _not_reproduced(failure: Failure) -> Diagnosis:
    return Diagnosis(
        summary="The test command passed.",
        root_cause="The failure was not reproduced. There is no failing behavior to patch.",
        status=CauseStatus.unknown,
        confidence="unknown",
        facts=["The test command exited 0."] if failure.exit_code == 0 else [],
        assumptions=["A passing command means this run did not observe the reported bug."],
        unresolved_questions=["Was the failure from a different revision or a different test command?"],
    )


def _command(test_command: str | None, test_target: str | None) -> str | None:
    if test_command:
        return test_command
    if test_target:
        return f"pytest {test_target} -q --tb=short"
    return None


def _read_traceback(path: Path | None, text: str | None) -> str | None:
    if text and text.strip():
        return text
    if path is None:
        return None
    if not path.is_file():
        raise ExplainerError(f"Traceback file does not exist: {path}")
    return path.read_text(encoding="utf-8")


def _prepare_workspace(store: SessionStore, session_id: str, project: Path, execution: str, auto_apply: bool) -> Path | None:
    if execution not in {"workspace", "docker"} and not auto_apply:
        return None
    destination = store.root / session_id / "workspace"
    return copy_project(project, destination)


def _ensure_workspace(store: SessionStore, data: SessionData) -> Path:
    if data.workspace and Path(data.workspace).is_dir():
        return Path(data.workspace)
    destination = store.directory(data.session_id) / "workspace"
    copy_project(Path(data.project_path), destination)
    data.workspace = str(destination)
    return destination


def _environment(execution: str, settings: Settings) -> EnvironmentInfo:
    python_version, system, pytest_version = runtime_versions()
    key_state = "set" if os.environ.get("XAI_API_KEY") else "unset"
    isolation = {"none": "none", "workspace": "workspace_copy", "docker": "docker"}.get(execution, execution)
    return EnvironmentInfo(
        python_version=python_version,
        platform=system,
        pytest_version=pytest_version,
        execution_mode=execution,
        isolation=isolation,
        isolation_limitations=isolation_notes(execution),
        config_identifiers=[
            f"EXPLAINER_PROVIDER={settings.provider}",
            f"XAI_MODEL={settings.xai_model}",
            f"XAI_API_KEY={key_state}",
        ],
    )


def _family_from_patch(report: DiagnosisReport) -> str | None:
    # The family is not stored on the patch. Constant-fit wording is in the summary.
    if report.proposed_patch is None:
        return None
    summary = report.proposed_patch.summary.lower()
    if "numeric constant" in summary:
        return "constant_fit"
    return "structural"


def _new_session_id() -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return f"{stamp}-{uuid.uuid4().hex[:8]}"


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _unique(items: list[str]) -> list[str]:
    seen: set[str] = set()
    ordered: list[str] = []
    for item in items:
        if item in seen:
            continue
        seen.add(item)
        ordered.append(item)
    return ordered
