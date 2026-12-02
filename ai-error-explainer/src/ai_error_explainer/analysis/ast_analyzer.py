"""Locate a function and the test that calls it."""

from __future__ import annotations

import ast
from dataclasses import dataclass
from pathlib import Path

from ai_error_explainer.analysis.safe_interpreter import base_env, eval_expr, prelude_from_source
from ai_error_explainer.analysis.symbol_index import Symbol


@dataclass
class CallSite:
    function_name: str
    module_hint: str | None
    args: list[object] | None
    lineno: int
    expected: object | None = None
    expect_raise: str | None = None
    coroutine: bool = False


def function_span(source: str, name: str) -> tuple[int, int] | None:
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return None
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            return node.lineno, node.end_lineno or node.lineno
    return None


def extract_call_site(source: str, failing_line: int | None, project_names: set[str]) -> CallSite | None:
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return None
    imports = _import_map(tree)
    env = prelude_from_source(source)
    env.update(base_env())
    functions = [
        node
        for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_")
    ]
    selected = _select_function(functions, failing_line)
    if selected is None:
        return None
    return _scan_test(selected, env, project_names, imports, failing_line)


def resolve_symbol(
    symbols: list[Symbol],
    name: str,
    module_hint: str | None,
    root: Path,
) -> Symbol | None:
    matches = [item for item in symbols if item.name == name]
    if module_hint:
        stem = module_hint.split(".")[-1]
        hinted = [item for item in matches if item.file_path.stem == stem]
        if hinted:
            matches = hinted
    implementation = []
    for item in matches:
        relative = item.file_path.relative_to(root).as_posix()
        name_only = item.file_path.name
        if name_only.startswith("test_") or "/tests/" in f"/{relative}" or relative.startswith("tests/"):
            continue
        implementation.append(item)
    pool = implementation or matches
    if not pool:
        return None
    return pool[0]


def _select_function(functions, failing_line: int | None):
    if failing_line is not None:
        for function in functions:
            end = function.end_lineno or function.lineno
            if function.lineno <= failing_line <= end:
                return function
    return functions[0] if functions else None


def _scan_test(function, env: dict, project_names: set[str], imports: dict[str, str], failing_line: int | None) -> CallSite | None:
    sites: list[CallSite] = []
    assigned: dict[str, CallSite] = {}
    for stmt in function.body:
        if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name):
            site = _site_from_expr(stmt.value, env, project_names, imports, stmt.lineno)
            if site is not None:
                sites.append(site)
                assigned[stmt.targets[0].id] = site
                continue
            try:
                env[stmt.targets[0].id] = eval_expr(stmt.value, env)
            except Exception:
                pass
            continue
        if isinstance(stmt, ast.Assert):
            site = _site_from_assert(stmt, env, project_names, imports, assigned)
            if site is not None:
                sites.append(site)
            continue
        if isinstance(stmt, ast.With):
            site = _site_from_raises(stmt, env, project_names, imports)
            if site is not None:
                sites.append(site)
    if not sites:
        return None
    if failing_line is not None:
        exact = [site for site in sites if site.lineno == failing_line]
        if exact:
            return exact[-1]
        containing = [site for site in sites if site.lineno <= failing_line]
        if containing:
            return containing[-1]
    return sites[-1]


def _site_from_assert(stmt: ast.Assert, env, project_names, imports, assigned: dict[str, CallSite]) -> CallSite | None:
    test = stmt.test
    if not isinstance(test, ast.Compare) or len(test.ops) != 1 or not isinstance(test.ops[0], ast.Eq):
        return None
    left, right = test.left, test.comparators[0]
    left_site = _site_from_expr(left, env, project_names, imports, stmt.lineno)
    right_site = _site_from_expr(right, env, project_names, imports, stmt.lineno)
    if left_site is not None:
        left_site.expected = _try_eval(right, env)
        return left_site
    if right_site is not None:
        right_site.expected = _try_eval(left, env)
        return right_site
    if isinstance(left, ast.Name) and left.id in assigned:
        assigned[left.id].expected = _try_eval(right, env)
        return assigned[left.id]
    if isinstance(right, ast.Name) and right.id in assigned:
        assigned[right.id].expected = _try_eval(left, env)
        return assigned[right.id]
    return None


def _site_from_raises(stmt: ast.With, env, project_names, imports) -> CallSite | None:
    exc_name = None
    for item in stmt.items:
        call = item.context_expr
        if isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute) and call.func.attr == "raises":
            if call.args and isinstance(call.args[0], ast.Name):
                exc_name = call.args[0].id
    if exc_name is None:
        return None
    for child in stmt.body:
        expr = child.value if isinstance(child, ast.Expr) else None
        if expr is None:
            continue
        site = _site_from_expr(expr, env, project_names, imports, child.lineno)
        if site is not None:
            site.expect_raise = exc_name
            site.lineno = stmt.lineno
            return site
    return None


def _site_from_expr(expr: ast.AST, env, project_names, imports, lineno: int) -> CallSite | None:
    call, coroutine = _unwrap(expr)
    if not isinstance(call, ast.Call):
        return None
    name, module = _call_identity(call, project_names)
    if name is None:
        return None
    return CallSite(
        function_name=name,
        module_hint=imports.get(name, module),
        args=_try_args(call, env),
        lineno=lineno,
        coroutine=coroutine,
    )


def _unwrap(expr: ast.AST) -> tuple[ast.AST, bool]:
    if isinstance(expr, ast.Await):
        inner, _ = _unwrap(expr.value)
        return inner, True
    if isinstance(expr, ast.Call) and expr.args:
        func = expr.func
        if isinstance(func, ast.Attribute) and func.attr == "run":
            inner, _ = _unwrap(expr.args[0])
            return inner, True
        if isinstance(func, ast.Name) and func.id in {"wait", "run"}:
            inner, _ = _unwrap(expr.args[0])
            return inner, True
    return expr, False


def _call_identity(call: ast.Call, project_names: set[str]) -> tuple[str | None, str | None]:
    func = call.func
    if isinstance(func, ast.Name) and func.id in project_names:
        return func.id, None
    if isinstance(func, ast.Attribute) and func.attr in project_names:
        module = func.value.id if isinstance(func.value, ast.Name) else None
        return func.attr, module
    return None, None


def _try_eval(node: ast.AST, env: dict):
    try:
        return eval_expr(node, env)
    except Exception:
        return None


def _try_args(call: ast.Call, env: dict) -> list[object] | None:
    if call.keywords:
        return None
    try:
        return [eval_expr(arg, env) for arg in call.args]
    except Exception:
        return None


def _import_map(tree: ast.AST) -> dict[str, str]:
    mapping: dict[str, str] = {}
    if not isinstance(tree, ast.Module):
        return mapping
    for node in tree.body:
        if isinstance(node, ast.ImportFrom) and node.module:
            for alias in node.names:
                mapping[alias.asname or alias.name] = node.module
        elif isinstance(node, ast.Import):
            for alias in node.names:
                local = alias.asname or alias.name.split(".")[0]
                mapping[local] = alias.name
    return mapping
