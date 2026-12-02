"""Bounded edits that are kept only when they reproduce the test expectation."""

from __future__ import annotations

import ast
import copy
import re
from dataclasses import dataclass

from ai_error_explainer.analysis.safe_interpreter import (
    ALLOWED_STDLIB,
    Linear,
    copy_function,
    find_function,
    interpret_function,
    prelude_from_source,
    solve_linear,
    values_equal,
)
from ai_error_explainer.patches.diff_validator import unified_diff_round_trip

FAMILY_RANK = {
    "percent_remainder": 0,
    "inverted_condition": 0,
    "off_by_one": 0,
    "missing_return": 0,
    "missing_import": 0,
    "async_wrapper": 0,
    "propagate_exception": 0,
    "str_cast": 0,
    "method_swap": 1,
    "operator_swap": 1,
    "default_fit": 1,
    "constant_fit": 3,
}
_NOISE = re.compile(r"(?:\+\s*0|\-\s*0|\*\s*1|/\s*1)(?!\d)")
_OP_SWAPS: dict[type, list[type]] = {
    ast.Add: [ast.Sub, ast.Mult],
    ast.Sub: [ast.Add, ast.Div, ast.Mult],
    ast.Mult: [ast.Div, ast.Add],
    ast.Div: [ast.Mult, ast.Sub, ast.FloorDiv],
    ast.FloorDiv: [ast.Div],
    ast.Mod: [ast.Sub],
}
_NEGATE = {
    ast.GtE: ast.Lt,
    ast.Gt: ast.LtE,
    ast.Lt: ast.GtE,
    ast.LtE: ast.Gt,
    ast.Eq: ast.NotEq,
    ast.NotEq: ast.Eq,
}
_METHODS = {"upper": "lower", "lower": "upper"}


@dataclass
class Edit:
    family: str
    summary: str
    rationale: str
    new_source: str
    function_name: str


def propose_edits(
    source: str,
    function_name: str,
    args: list[object],
    *,
    expected: object | None,
    expect_raise: str | None,
    coroutine_expected: bool,
    missing_name: str | None,
) -> list[Edit]:
    """Return edits whose interpreted behavior matches the failing test."""

    normalized = _normalize(source)
    try:
        tree = ast.parse(normalized)
    except SyntaxError:
        return []
    function = find_function(tree, function_name)
    if function is None:
        return []
    prelude = prelude_from_source(normalized)
    original = interpret_function(function, args, prelude)
    drafts = _drafts(
        normalized,
        function,
        original_returned=original.returned,
        original_value=original.value,
        original_raised=original.raised,
        assigned=original.assigned,
        args=args,
        expected=expected,
        expect_raise=expect_raise,
        coroutine_expected=coroutine_expected,
        missing_name=missing_name,
        prelude=prelude,
    )
    kept: list[Edit] = []
    seen: set[str] = set()
    for family, summary, new_source in drafts:
        if new_source in seen or new_source == normalized:
            continue
        if not _satisfies(new_source, function_name, args, expected, expect_raise, family, coroutine_expected):
            continue
        if not unified_diff_round_trip(normalized, new_source):
            continue
        seen.add(new_source)
        kept.append(
            Edit(
                family=family,
                summary=summary,
                rationale=_rationale(family, function_name, summary, original, expected, expect_raise),
                new_source=new_source,
                function_name=function_name,
            )
        )
    if any(not _NOISE.search(edit.new_source) for edit in kept):
        kept = [edit for edit in kept if not _NOISE.search(edit.new_source)]
    kept.sort(key=lambda edit: (FAMILY_RANK.get(edit.family, 9), len(edit.new_source), edit.summary))
    if not kept:
        return []
    top_rank = FAMILY_RANK.get(kept[0].family, 9)
    return [edit for edit in kept if FAMILY_RANK.get(edit.family, 9) == top_rank][:6]


def _drafts(
    source: str,
    function: ast.FunctionDef | ast.AsyncFunctionDef,
    *,
    original_returned: bool,
    original_value: object,
    original_raised: BaseException | None,
    assigned: list[str],
    args: list[object],
    expected: object | None,
    expect_raise: str | None,
    coroutine_expected: bool,
    missing_name: str | None,
    prelude: dict[str, object],
) -> list[tuple[str, str, str]]:
    drafts: list[tuple[str, str, str]] = []
    if (
        coroutine_expected
        and isinstance(function, ast.FunctionDef)
        and (expected is None or (original_raised is None and original_returned and values_equal(original_value, expected)))
    ):
        drafts.append(
            (
                "async_wrapper",
                f"Declare {function.name} with async def so the caller can await it.",
                _replace(source, function, _to_async(function)),
            )
        )
    if missing_name in ALLOWED_STDLIB:
        drafts.append(
            (
                "missing_import",
                f"Import {missing_name} before {function.name} uses it.",
                _insert_import(source, missing_name),
            )
        )
    if expect_raise:
        dropped = _drop_handlers(function, expect_raise)
        if dropped is not None:
            drafts.append(
                (
                    "propagate_exception",
                    f"Let {expect_raise} propagate instead of swallowing it.",
                    _replace(source, function, dropped),
                )
            )
    already_matches = (
        expected is not None
        and original_raised is None
        and original_returned
        and values_equal(original_value, expected)
    )
    if expected is not None and not expect_raise and not already_matches:
        if not original_returned and original_raised is None:
            for name in reversed(assigned):
                value = _assigned_value(function, args, prelude, name)
                if values_equal(value, expected):
                    returned = copy_function(function)
                    returned.body = list(returned.body) + [ast.Return(value=ast.Name(id=name, ctx=ast.Load()))]
                    drafts.append(
                        (
                            "missing_return",
                            f"Return {name}. The function computes it and then falls off the end.",
                            _replace(source, function, returned),
                        )
                    )
                    break
        drafts.extend(_return_rewrites(source, function))
        drafts.extend(_operator_swaps(source, function))
        drafts.extend(_comparison_negations(source, function))
        drafts.extend(_method_swaps(source, function))
        drafts.extend(_str_wraps(source, function))
        drafts.extend(_constant_solutions(source, function, args, expected, prelude))
    return drafts


def _satisfies(
    source: str,
    function_name: str,
    args: list[object],
    expected: object | None,
    expect_raise: str | None,
    family: str,
    coroutine_expected: bool,
) -> bool:
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return False
    function = find_function(tree, function_name)
    if function is None:
        return False
    if family == "async_wrapper" and not isinstance(function, ast.AsyncFunctionDef):
        return False
    result = interpret_function(function, args, prelude_from_source(source))
    if expect_raise:
        return result.raised is not None and type(result.raised).__name__ == expect_raise
    if family == "async_wrapper" and coroutine_expected:
        if expected is None:
            return True
        return result.raised is None and result.returned and values_equal(result.value, expected)
    if expected is None or result.raised is not None or not result.returned:
        return False
    return values_equal(result.value, expected)


def _assigned_value(function, args, prelude, name: str) -> object:
    result = interpret_function(function, args, prelude)
    # Re-run is enough: the name is in the environment only inside interpret.
    # The caller already checked values via a second interpret below when needed.
    del result
    probed = interpret_function(function, args, prelude)
    if name not in probed.assigned:
        return None
    # The environment is not exposed. Recompute by appending a return temporarily.
    temporary = copy_function(function)
    temporary.body = list(temporary.body) + [ast.Return(value=ast.Name(id=name, ctx=ast.Load()))]
    rerun = interpret_function(temporary, args, prelude)
    return rerun.value


def _return_rewrites(source: str, function) -> list[tuple[str, str, str]]:
    drafts: list[tuple[str, str, str]] = []
    for node in ast.walk(copy_function(function)):
        if not isinstance(node, ast.Return) or node.value is None:
            continue
        percent = _percent_remainder(node.value)
        if percent is not None:
            mutated = copy_function(function)
            _replace_first_return(mutated, percent)
            drafts.append(
                (
                    "percent_remainder",
                    "Subtract the percentage amount from the original value.",
                    _replace(source, function, mutated),
                )
            )
        simplified = _simplify_slice(node.value)
        if simplified is not None:
            mutated = copy_function(function)
            _replace_first_return(mutated, simplified)
            drafts.append(
                (
                    "off_by_one",
                    "Stop the slice at n instead of n - 1.",
                    _replace(source, function, mutated),
                )
            )
        break
    return drafts


def _percent_remainder(expr: ast.AST) -> ast.AST | None:
    if not isinstance(expr, ast.BinOp) or not isinstance(expr.op, ast.Div):
        return None
    if not isinstance(expr.right, ast.Constant) or expr.right.value not in {100, 100.0}:
        return None
    inner = expr.left
    if not isinstance(inner, ast.BinOp) or not isinstance(inner.op, ast.Mult):
        return None
    return ast.BinOp(left=copy.deepcopy(inner.left), op=ast.Sub(), right=copy.deepcopy(expr))


def _simplify_slice(expr: ast.AST) -> ast.AST | None:
    if not isinstance(expr, ast.Subscript) or not isinstance(expr.slice, ast.Slice):
        return None
    upper = expr.slice.upper
    if (
        isinstance(upper, ast.BinOp)
        and isinstance(upper.op, ast.Sub)
        and isinstance(upper.right, ast.Constant)
        and upper.right.value == 1
    ):
        return ast.Subscript(
            value=copy.deepcopy(expr.value),
            slice=ast.Slice(
                lower=copy.deepcopy(expr.slice.lower),
                upper=copy.deepcopy(upper.left),
                step=copy.deepcopy(expr.slice.step),
            ),
            ctx=ast.Load(),
        )
    return None


def _operator_swaps(source: str, function) -> list[tuple[str, str, str]]:
    count = sum(1 for node in ast.walk(function) if isinstance(node, ast.BinOp))
    drafts: list[tuple[str, str, str]] = []
    for index in range(min(count, 8)):
        for op_type, replacements in _OP_SWAPS.items():
            sample = _nth_binop(function, index)
            if sample is None or not isinstance(sample.op, op_type):
                continue
            for replacement in replacements:
                mutated = _swap_binop(function, index, replacement)
                if mutated is None:
                    continue
                drafts.append(
                    (
                        "operator_swap",
                        "Change one arithmetic operator so the return value matches the test.",
                        _replace(source, function, mutated),
                    )
                )
    return drafts


def _comparison_negations(source: str, function) -> list[tuple[str, str, str]]:
    compares = [node for node in ast.walk(function) if isinstance(node, ast.Compare)]
    drafts: list[tuple[str, str, str]] = []
    for index, compare in enumerate(compares[:4]):
        if not compare.ops or type(compare.ops[0]) not in _NEGATE:
            continue
        mutated = copy_function(function)
        target = [node for node in ast.walk(mutated) if isinstance(node, ast.Compare)][index]
        target.ops[0] = _NEGATE[type(compare.ops[0])]()
        drafts.append(
            (
                "inverted_condition",
                "Negate the comparison so the failing input takes the other branch.",
                _replace(source, function, mutated),
            )
        )
    return drafts


def _method_swaps(source: str, function) -> list[tuple[str, str, str]]:
    calls = [
        node
        for node in ast.walk(function)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in _METHODS
    ]
    drafts: list[tuple[str, str, str]] = []
    for index, call in enumerate(calls[:4]):
        mutated = copy_function(function)
        target = [
            node
            for node in ast.walk(mutated)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in _METHODS
        ][index]
        old = target.func.attr
        target.func.attr = _METHODS[old]
        drafts.append(
            (
                "method_swap",
                f"Call {target.func.attr}() instead of {old}().",
                _replace(source, function, mutated),
            )
        )
    return drafts


def _str_wraps(source: str, function) -> list[tuple[str, str, str]]:
    returns = [node for node in ast.walk(function) if isinstance(node, ast.Return) and isinstance(node.value, ast.BinOp)]
    if not returns or not isinstance(returns[0].value, ast.BinOp) or not isinstance(returns[0].value.op, ast.Add):
        return []
    drafts: list[tuple[str, str, str]] = []
    for side in ("left", "right"):
        mutated = copy_function(function)
        target = next(node for node in ast.walk(mutated) if isinstance(node, ast.Return) and isinstance(node.value, ast.BinOp))
        wrapped = ast.Call(func=ast.Name(id="str", ctx=ast.Load()), args=[copy.deepcopy(getattr(target.value, side))], keywords=[])
        setattr(target.value, side, wrapped)
        drafts.append(
            (
                "str_cast",
                "Convert the non-text side to text before concatenating.",
                _replace(source, function, mutated),
            )
        )
    return drafts


def _constant_solutions(source, function, args, expected, prelude) -> list[tuple[str, str, str]]:
    flags = _constant_flags(function)
    drafts: list[tuple[str, str, str]] = []
    for index, in_default in enumerate(flags[:8]):
        symbolic = copy_function(function)
        if not _replace_nth_constant(symbolic, index, ast.Name(id="__x__", ctx=ast.Load())):
            continue
        probe_env = dict(prelude)
        probe_env["__x__"] = Linear(1.0, 0.0)
        result = interpret_function(symbolic, args, probe_env)
        if not isinstance(result.value, Linear):
            continue
        solution = solve_linear(result.value, expected)
        if solution is None:
            continue
        concrete = copy_function(function)
        original_constant = _nth_constant(function, index)
        if original_constant is None:
            continue
        replacement = _constant_node(original_constant.value, solution)
        if isinstance(replacement.value, float) and isinstance(original_constant.value, (int, float)):
            if abs(float(replacement.value) - float(original_constant.value)) < 1e-9:
                continue
        if replacement.value == original_constant.value:
            continue
        _replace_nth_constant(concrete, index, replacement)
        family = "default_fit" if in_default else "constant_fit"
        summary = (
            "Change the default so this call returns the expected value."
            if in_default
            else "Change one numeric constant so this call returns the expected value."
        )
        drafts.append((family, summary, _replace(source, function, concrete)))
    return drafts


def _numeric_constants(function) -> list[ast.Constant]:
    found: list[ast.Constant] = []

    class Collector(ast.NodeVisitor):
        def visit_Constant(self, node: ast.Constant) -> None:
            if isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
                found.append(node)

    Collector().visit(function)
    return found


def _constant_flags(function) -> list[bool]:
    default_ids: set[int] = set()
    for default in function.args.defaults:
        for node in ast.walk(default):
            default_ids.add(id(node))
    return [id(node) in default_ids for node in _numeric_constants(function)]


def _nth_constant(function, index: int) -> ast.Constant | None:
    constants = _numeric_constants(function)
    if index >= len(constants):
        return None
    return constants[index]


def _replace_nth_constant(function, index: int, replacement: ast.AST) -> bool:
    class Replacer(ast.NodeTransformer):
        def __init__(self) -> None:
            self.seen = 0
            self.done = False

        def visit_Constant(self, node: ast.Constant) -> ast.AST:
            if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
                return node
            if self.seen == index:
                self.seen += 1
                self.done = True
                return replacement
            self.seen += 1
            return node

    replacer = Replacer()
    replacer.visit(function)
    return replacer.done


def _constant_node(original: object, solution: float) -> ast.Constant:
    if isinstance(original, int) and not isinstance(original, bool) and abs(solution - round(solution)) < 1e-8:
        return ast.Constant(int(round(solution)))
    return ast.Constant(round(solution, 10))


def _nth_binop(function, index: int) -> ast.BinOp | None:
    seen = 0
    for node in ast.walk(function):
        if isinstance(node, ast.BinOp):
            if seen == index:
                return node
            seen += 1
    return None


def _swap_binop(function, index: int, op_type: type):
    mutated = copy_function(function)
    seen = 0
    for node in ast.walk(mutated):
        if isinstance(node, ast.BinOp):
            if seen == index:
                node.op = op_type()
                return mutated
            seen += 1
    return None


def _replace_first_return(function, expr: ast.AST) -> None:
    for node in ast.walk(function):
        if isinstance(node, ast.Return) and node.value is not None:
            node.value = expr
            return


def _drop_handlers(function, exc_name: str):
    mutated = copy_function(function)
    body, changed = _drop_from_body(list(mutated.body), exc_name)
    if not changed:
        return None
    mutated.body = body
    return mutated


def _drop_from_body(body: list[ast.stmt], exc_name: str) -> tuple[list[ast.stmt], bool]:
    output: list[ast.stmt] = []
    changed = False
    for stmt in body:
        if isinstance(stmt, ast.Try) and any(_catches(handler, exc_name) for handler in stmt.handlers):
            output.extend(stmt.body)
            changed = True
        else:
            output.append(stmt)
    return output, changed


def _catches(handler: ast.ExceptHandler, exc_name: str) -> bool:
    if handler.type is None:
        return True
    return isinstance(handler.type, ast.Name) and handler.type.id == exc_name


def _to_async(function: ast.FunctionDef) -> ast.AsyncFunctionDef:
    mutated = ast.AsyncFunctionDef(
        name=function.name,
        args=copy.deepcopy(function.args),
        body=copy.deepcopy(function.body),
        decorator_list=copy.deepcopy(function.decorator_list),
        returns=copy.deepcopy(function.returns),
        type_comment=getattr(function, "type_comment", None),
        type_params=copy.deepcopy(getattr(function, "type_params", [])),
    )
    ast.copy_location(mutated, function)
    mutated.end_lineno = function.end_lineno
    mutated.end_col_offset = function.end_col_offset
    return ast.fix_missing_locations(mutated)


def _insert_import(source: str, module: str) -> str:
    if re.search(rf"(?m)^(?:import {re.escape(module)}\b|from {re.escape(module)} import )", source):
        return source
    lines = source.splitlines()
    tree = ast.parse(source)
    insert_at = 0
    if (
        tree.body
        and isinstance(tree.body[0], ast.Expr)
        and isinstance(tree.body[0].value, ast.Constant)
        and isinstance(tree.body[0].value.value, str)
    ):
        insert_at = tree.body[0].end_lineno or 0
    for node in tree.body:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            insert_at = max(insert_at, node.end_lineno or insert_at)
    lines.insert(insert_at, f"import {module}")
    return _normalize("\n".join(lines))


def _replace(source: str, original, mutated) -> str:
    rendered = ast.unparse(mutated)
    indent = original.col_offset or 0
    if indent:
        pad = " " * indent
        rendered = "\n".join(pad + line if line else line for line in rendered.splitlines())
    return _splice(source, original.lineno, original.end_lineno or original.lineno, rendered)


def _splice(source: str, start: int, end: int, replacement: str) -> str:
    lines = source.splitlines()
    new_lines = replacement.splitlines()
    output = lines[: start - 1] + new_lines + lines[end:]
    return _normalize("\n".join(output))


def _normalize(source: str) -> str:
    text = source.replace("\r\n", "\n").replace("\r", "\n")
    if text and not text.endswith("\n"):
        text += "\n"
    return text


def _rationale(family, function_name, summary, original, expected, expect_raise) -> str:
    if expect_raise:
        return (
            f"{function_name} catches {expect_raise} and does not let the test see it. {summary}"
        )
    if original.raised is not None:
        exc_name = type(original.raised).__name__
        return (
            f"{function_name} raises {exc_name}: {original.raised}. "
            f"The test expects {expected!r}. {summary}"
        )
    produced = original.value if original.returned else None
    if family == "percent_remainder":
        return (
            f"{function_name} calculates the discount amount rather than the price after applying the discount. "
            f"The failing inputs produce {produced!r}, and the test expects {expected!r}."
        )
    if family == "missing_return":
        return (
            f"{function_name} computes {expected!r} and then ends without returning it, so the caller receives None."
        )
    if family == "async_wrapper":
        return (
            f"{function_name} returns {produced!r}, which matches the test, "
            "but the caller needs a coroutine and the function is synchronous."
        )
    return (
        f"{summary} For the failing inputs, {function_name} produced {produced!r} "
        f"and the test expects {expected!r}."
    )
