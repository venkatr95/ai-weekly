"""Explain a failure from code the interpreter can actually check."""

from __future__ import annotations

import re
from dataclasses import dataclass

from ai_error_explainer.analysis.context_retriever import Investigation, investigate
from ai_error_explainer.analysis.evidence_collector import validate_evidence
from ai_error_explainer.analysis.mutations import Edit, propose_edits
from ai_error_explainer.analysis.safe_interpreter import find_function, interpret_function, prelude_from_source
from ai_error_explainer.analysis.source_loader import excerpt, read_source
from ai_error_explainer.project.scanner import ProjectIndex
from ai_error_explainer.schemas.diagnosis import CauseStatus, CodeEvidence, Diagnosis
from ai_error_explainer.schemas.failure import Failure, FailureCategory

import ast

_MODULE = re.compile(r"No module named ['\"]([^'\"]+)['\"]")


@dataclass
class Analysis:
    diagnosis: Diagnosis
    edits: list[Edit]
    relative_path: str | None
    before: str
    investigation: Investigation


def analyze_failure(index: ProjectIndex, failure: Failure) -> Analysis:
    found = investigate(index, failure)
    if failure.category == FailureCategory.dependency or (
        failure.exception_type == "ModuleNotFoundError" and found.symbol is None
    ):
        return Analysis(_dependency(failure), [], None, "", found)
    if found.symbol is None or found.call is None or found.call.args is None:
        return Analysis(_unknown(failure, found), [], found.relative_path, found.source, found)
    edits = propose_edits(
        found.source,
        found.symbol.name,
        found.call.args,
        expected=found.call.expected,
        expect_raise=found.expect_raise or found.call.expect_raise,
        coroutine_expected=found.coroutine_expected,
        missing_name=found.missing_name,
    )
    evidence = _evidence(found)
    problems = validate_evidence(evidence, index.root)
    if problems:
        evidence = []
    diagnosis = _diagnosis(failure, found, edits, evidence, problems)
    return Analysis(diagnosis, edits, found.relative_path, found.source, found)


def _diagnosis(failure, found: Investigation, edits: list[Edit], evidence, problems: list[str]) -> Diagnosis:
    facts = _facts(failure, found)
    assumptions = [
        "The failing test is the behavior the change should restore.",
        "A single example can rule out edits that do not fit it, and it cannot prove the edit is unique.",
    ]
    questions: list[str] = []
    if problems:
        questions.append("Some source excerpts could not be checked against the files on disk.")
    alternatives = [edit.summary for edit in edits[1:]]
    if not edits:
        questions.append("No bounded edit reproduced the expected result.")
        status = CauseStatus.likely if facts else CauseStatus.unknown
        if found.symbol is None:
            status = CauseStatus.unknown
        root = _mismatch_text(found) or "The available code and the failure do not identify a root cause."
        summary = "The failure is only partly explained."
    else:
        status = CauseStatus.likely if not alternatives else CauseStatus.possible
        root = edits[0].rationale
        summary = edits[0].summary
    return Diagnosis(
        summary=summary,
        root_cause=root,
        status=status,
        confidence=status.value,
        evidence=evidence,
        alternative_hypotheses=alternatives,
        affected_files=[found.relative_path] if found.relative_path and edits else [],
        unresolved_questions=questions,
        execution_path=_path_text(found),
        facts=facts,
        assumptions=assumptions,
    )


def _facts(failure: Failure, found: Investigation) -> list[str]:
    facts: list[str] = []
    if failure.exception_type or failure.message:
        first = failure.message.strip().splitlines()[0] if failure.message.strip() else failure.exception_type
        facts.append(f"The failure reports {failure.exception_type or 'an error'}: {first}")
    if found.call and found.call.args is not None and found.symbol is not None:
        rendered_args = ", ".join(repr(arg) for arg in found.call.args)
        if found.call.expected is not None:
            facts.append(
                f"The test calls {found.call.function_name}({rendered_args}) and expects {found.call.expected!r}."
            )
        elif found.expect_raise:
            facts.append(
                f"The test calls {found.call.function_name}({rendered_args}) and expects {found.expect_raise} to propagate."
            )
        try:
            tree = ast.parse(found.source)
            function = find_function(tree, found.symbol.name)
        except SyntaxError:
            function = None
        if function is not None:
            result = interpret_function(function, found.call.args, prelude_from_source(found.source))
            if result.raised is not None:
                facts.append(
                    f"Reading {found.symbol.name} raises {type(result.raised).__name__}: {result.raised}."
                )
            elif result.returned:
                facts.append(f"Reading {found.symbol.name} returns {result.value!r} for those inputs.")
            else:
                facts.append(f"Reading {found.symbol.name} ends without a return value.")
    return facts


def _mismatch_text(found: Investigation) -> str:
    if found.symbol is None or found.call is None:
        return ""
    if found.call.expected is not None:
        return (
            f"{found.symbol.name} does not produce {found.call.expected!r} for the failing inputs, "
            "and none of the bounded edits did either."
        )
    if found.expect_raise:
        return f"{found.symbol.name} does not raise {found.expect_raise} for the failing inputs."
    return ""


def _path_text(found: Investigation) -> str:
    if found.call is None or found.symbol is None:
        return "The traceback does not connect the failure to a project function."
    args = ", ".join(repr(arg) for arg in (found.call.args or []))
    return f"The failing test reaches {found.symbol.name}({args}) in {found.relative_path}."


def _evidence(found: Investigation) -> list[CodeEvidence]:
    items: list[CodeEvidence] = []
    if found.symbol is not None and found.source and found.relative_path:
        items.append(
            CodeEvidence(
                evidence_id="E1",
                file_path=found.relative_path,
                start_line=found.symbol.lineno,
                end_line=found.symbol.end_lineno,
                excerpt=excerpt(found.source, found.symbol.lineno, found.symbol.end_lineno),
                explanation=f"This is the definition of {found.symbol.name}.",
            )
        )
    if found.test_source and found.test_relative and found.test_span:
        start, end = found.test_span
        items.append(
            CodeEvidence(
                evidence_id="E2",
                file_path=found.test_relative,
                start_line=start,
                end_line=end,
                excerpt=excerpt(found.test_source, start, end),
                explanation="This test states the expected behavior.",
            )
        )
    return items


def _dependency(failure: Failure) -> Diagnosis:
    match = _MODULE.search(failure.message or "")
    name = match.group(1) if match else "the missing package"
    return Diagnosis(
        summary=f"Python cannot import {name}.",
        root_cause=(
            f"The test run fails because {name} is not installed. "
            "This tool does not install dependencies."
        ),
        status=CauseStatus.unknown,
        confidence="unknown",
        unresolved_questions=[f"Is {name} declared by the project, and is it installed in the test environment?"],
        assumptions=["A missing import at collection time is an environment problem, not a one-line logic bug."],
        facts=[(failure.message or "").splitlines()[0] or "ModuleNotFoundError"],
    )


def _unknown(failure: Failure, found: Investigation) -> Diagnosis:
    if found.symbol is None:
        cause = "The failure output does not identify a project function that can be diagnosed from the files on disk."
    else:
        cause = "The failing test's inputs or expected value could not be read precisely enough to propose a fix."
    return Diagnosis(
        summary="There is not enough evidence for a responsible diagnosis.",
        root_cause=cause,
        status=CauseStatus.unknown,
        confidence="unknown",
        evidence=_evidence(found),
        unresolved_questions=["Which function, inputs, and expected result should the diagnosis be checked against?"],
        execution_path=_path_text(found),
        facts=[(failure.message or "No failure details were captured.").splitlines()[0]],
    )
