"""Choose the implementation file and test file that explain a failure."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from ai_error_explainer.analysis.ast_analyzer import CallSite, extract_call_site, resolve_symbol
from ai_error_explainer.analysis.source_loader import read_source
from ai_error_explainer.analysis.symbol_index import Symbol, index_symbols
from ai_error_explainer.project.scanner import ProjectIndex
from ai_error_explainer.schemas.failure import Failure
from ai_error_explainer.security import is_test_path

_NAME_ERROR = re.compile(r"name '([^']+)' is not defined")
_RAISES = re.compile(r"DID NOT RAISE <class '([^']+)'>")
_COROUTINE = re.compile(r"coroutine was expected|can't be used in 'await'", re.IGNORECASE)


@dataclass
class Investigation:
    symbol: Symbol | None
    source: str
    relative_path: str | None
    call: CallSite | None
    test_source: str | None
    test_relative: str | None
    test_span: tuple[int, int] | None
    missing_name: str | None
    coroutine_expected: bool
    expect_raise: str | None


def investigate(index: ProjectIndex, failure: Failure) -> Investigation:
    symbols = index_symbols(index.python_files)
    names = {item.name for item in symbols}
    test_path, test_source, failing_line = _locate_test(index, failure)
    call = extract_call_site(test_source, failing_line, names) if test_source else None
    symbol = _symbol_from_frames(index, failure, symbols) or (
        resolve_symbol(symbols, call.function_name, call.module_hint, index.root) if call else None
    )
    source = ""
    relative = None
    if symbol is not None:
        source = read_source(symbol.file_path)
        relative = symbol.file_path.relative_to(index.root).as_posix()
    message = failure.message or ""
    missing = _NAME_ERROR.search(message)
    raises = _RAISES.search(message)
    expect_raise = call.expect_raise if call and call.expect_raise else (raises.group(1) if raises else None)
    if call and expect_raise and call.expect_raise is None:
        call.expect_raise = expect_raise
    coroutine = bool(_COROUTINE.search(message)) or bool(call and call.coroutine and _COROUTINE.search(message))
    # A test that passes the call to asyncio.run is only an async bug when the
    # failure says a coroutine was required. The call flag alone is not enough.
    if call and not _COROUTINE.search(message):
        call.coroutine = False
    test_span = None
    if test_source and call:
        test_span = _test_span(test_source, failing_line)
    return Investigation(
        symbol=symbol,
        source=source,
        relative_path=relative,
        call=call,
        test_source=test_source,
        test_relative=test_path.relative_to(index.root).as_posix() if test_path else None,
        test_span=test_span,
        missing_name=missing.group(1) if missing else None,
        coroutine_expected=bool(_COROUTINE.search(message)),
        expect_raise=expect_raise,
    )


def _locate_test(index: ProjectIndex, failure: Failure) -> tuple[Path | None, str | None, int | None]:
    candidates: list[tuple[Path, int | None]] = []
    for frame in failure.stack_frames:
        if not frame.file_path:
            continue
        path = _match_project_file(index, frame.file_path)
        if path is None:
            continue
        relative = path.relative_to(index.root).as_posix()
        if is_test_path(relative):
            candidates.append((path, frame.line_number))
    if failure.nodeid and "::" in failure.nodeid:
        file_part = failure.nodeid.split("::", 1)[0]
        path = _match_project_file(index, file_part)
        if path is not None:
            line = candidates[0][1] if candidates else None
            return path, read_source(path), line
    if candidates:
        path, line = candidates[0]
        return path, read_source(path), line
    if failure.test_name:
        for path in index.test_files:
            try:
                text = read_source(path)
            except OSError:
                continue
            if f"def {failure.test_name}" in text:
                return path, text, failure.line_number
    return None, None, None


def _symbol_from_frames(index: ProjectIndex, failure: Failure, symbols: list[Symbol]) -> Symbol | None:
    for frame in reversed(failure.stack_frames):
        if not frame.file_path or not frame.function:
            continue
        path = _match_project_file(index, frame.file_path)
        if path is None:
            continue
        relative = path.relative_to(index.root).as_posix()
        if is_test_path(relative):
            continue
        for symbol in symbols:
            if symbol.file_path == path and symbol.name == frame.function:
                return symbol
    return None


def _match_project_file(index: ProjectIndex, raw: str) -> Path | None:
    normalized = raw.replace("\\", "/")
    for path in index.python_files:
        relative = path.relative_to(index.root).as_posix()
        if normalized == relative or normalized.endswith("/" + relative):
            return path
    candidate = Path(normalized)
    if candidate.is_file():
        try:
            candidate.resolve().relative_to(index.root)
        except ValueError:
            return None
        return candidate.resolve()
    return None


def _test_span(source: str, failing_line: int | None) -> tuple[int, int] | None:
    import ast

    try:
        tree = ast.parse(source)
    except SyntaxError:
        return None
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_"):
            end = node.end_lineno or node.lineno
            if failing_line is None or node.lineno <= failing_line <= end:
                return node.lineno, end
    return None
