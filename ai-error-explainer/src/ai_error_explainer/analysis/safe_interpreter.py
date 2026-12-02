"""Execute a tiny pure subset of Python so candidate edits can be checked.

The interpreter refuses imports, file access, and calls outside a small allow list.
It is a filter for proposed edits, not a sandbox for the user's project.
"""

from __future__ import annotations

import ast
import copy
import importlib
import math
import operator
from dataclasses import dataclass, field

ALLOWED_STDLIB = {"math", "statistics", "decimal", "fractions", "json", "re", "itertools", "functools", "collections"}
SAFE_TYPES = (str, list, dict, tuple, set, int, float, bool)
SAFE_BUILTINS: dict[str, object] = {
    "len": len,
    "range": range,
    "int": int,
    "float": float,
    "str": str,
    "abs": abs,
    "min": min,
    "max": max,
    "sum": sum,
    "round": round,
    "list": list,
    "dict": dict,
    "tuple": tuple,
    "set": set,
    "enumerate": enumerate,
    "zip": zip,
    "sorted": sorted,
    "reversed": reversed,
    "isinstance": isinstance,
    "bool": bool,
    "repr": repr,
}
_BINOPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
_CMPS = {
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
    ast.In: lambda left, right: left in right,
    ast.NotIn: lambda left, right: left not in right,
    ast.Is: operator.is_,
    ast.IsNot: operator.is_not,
}


class StepLimit(Exception):
    """The interpreted function ran too many steps."""


class Nonlinear(Exception):
    """A symbolic constant was used in a non-linear expression."""


class ReturnSignal(Exception):
    def __init__(self, value: object) -> None:
        self.value = value


@dataclass(frozen=True)
class Linear:
    """A value of the form a * x + b, used to solve one numeric constant."""

    a: float
    b: float

    def __add__(self, other: object) -> "Linear":
        other_l = as_linear(other)
        return Linear(self.a + other_l.a, self.b + other_l.b)

    def __radd__(self, other: object) -> "Linear":
        return self.__add__(other)

    def __sub__(self, other: object) -> "Linear":
        other_l = as_linear(other)
        return Linear(self.a - other_l.a, self.b - other_l.b)

    def __rsub__(self, other: object) -> "Linear":
        other_l = as_linear(other)
        return Linear(other_l.a - self.a, other_l.b - self.b)

    def __mul__(self, other: object) -> "Linear":
        other_l = as_linear(other)
        if self.a != 0 and other_l.a != 0:
            raise Nonlinear()
        if self.a == 0:
            return Linear(other_l.a * self.b, other_l.b * self.b)
        return Linear(self.a * other_l.b, self.b * other_l.b)

    def __rmul__(self, other: object) -> "Linear":
        return self.__mul__(other)

    def __truediv__(self, other: object) -> "Linear":
        other_l = as_linear(other)
        if other_l.a != 0 or other_l.b == 0:
            raise Nonlinear()
        return Linear(self.a / other_l.b, self.b / other_l.b)

    def __rtruediv__(self, other: object) -> "Linear":
        raise Nonlinear()


def as_linear(value: object) -> Linear:
    if isinstance(value, Linear):
        return value
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise Nonlinear()
    return Linear(0.0, float(value))


def solve_linear(value: Linear, expected: object) -> float | None:
    if isinstance(expected, bool) or not isinstance(expected, (int, float)):
        return None
    if abs(value.a) < 1e-12:
        return None
    solution = (float(expected) - value.b) / value.a
    if not math.isfinite(solution) or abs(solution) > 1_000_000:
        return None
    return solution


@dataclass
@dataclass
class ExecResult:
    value: object | None
    returned: bool
    raised: BaseException | None
    assigned: list[str] = field(default_factory=list)


@dataclass
class _State:
    env: dict[str, object]
    assigned: list[str]
    steps: int = 0

    def tick(self) -> None:
        self.steps += 1
        if self.steps > 5000:
            raise StepLimit()


def base_env() -> dict[str, object]:
    return dict(SAFE_BUILTINS)


def prelude_from_source(source: str) -> dict[str, object]:
    env = base_env()
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return env
    for node in tree.body:
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                if root not in ALLOWED_STDLIB:
                    continue
                module = importlib.import_module(alias.name)
                env[alias.asname or alias.name.split(".")[0]] = module
        elif isinstance(node, ast.ImportFrom) and node.module and node.names[0].name != "*":
            root = node.module.split(".")[0]
            if root not in ALLOWED_STDLIB:
                continue
            module = importlib.import_module(node.module)
            for alias in node.names:
                env[alias.asname or alias.name] = getattr(module, alias.name)
    return env


def values_equal(left: object, right: object) -> bool:
    if isinstance(left, bool) or isinstance(right, bool):
        return left == right
    if isinstance(left, (int, float)) and isinstance(right, (int, float)):
        return abs(float(left) - float(right)) <= 1e-9
    return left == right


def interpret_function(
    fn: ast.AST,
    args: list[object],
    prelude: dict[str, object],
    kwargs: dict[str, object] | None = None,
) -> ExecResult:
    if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
        return ExecResult(value=None, returned=False, raised=TypeError("not a function"))
    try:
        env = _bind(fn, args, kwargs or {}, prelude)
    except Exception as exc:
        return ExecResult(value=None, returned=False, raised=exc)
    state = _State(env=env, assigned=[])
    try:
        for stmt in fn.body:
            _exec_stmt(stmt, state)
    except ReturnSignal as signal:
        return ExecResult(value=signal.value, returned=True, raised=None, assigned=state.assigned)
    except Exception as exc:
        return ExecResult(value=None, returned=False, raised=exc, assigned=state.assigned)
    return ExecResult(value=None, returned=False, raised=None, assigned=state.assigned)


def eval_expr(node: ast.AST, env: dict[str, object]) -> object:
    state = _State(env=env, assigned=[])
    return _eval(node, state)


def _bind(
    fn: ast.FunctionDef | ast.AsyncFunctionDef,
    args: list[object],
    kwargs: dict[str, object],
    prelude: dict[str, object],
) -> dict[str, object]:
    env = dict(prelude)
    names = [arg.arg for arg in fn.args.args]
    defaults = list(fn.args.defaults)
    offset = len(names) - len(defaults)
    bound: dict[str, object] = {}
    for index, default in enumerate(defaults):
        bound[names[offset + index]] = _eval(default, _State(env=env, assigned=[]))
    if len(args) > len(names):
        raise TypeError("too many positional arguments")
    for name, value in zip(names, args):
        bound[name] = value
    for key, value in kwargs.items():
        if key not in names:
            raise TypeError(f"unexpected argument {key}")
        bound[key] = value
    missing = [name for name in names if name not in bound]
    if missing:
        raise TypeError("missing arguments: " + ", ".join(missing))
    env.update(bound)
    return env


def _exec_stmt(stmt: ast.stmt, state: _State) -> None:
    state.tick()
    if isinstance(stmt, ast.Pass):
        return
    if isinstance(stmt, ast.Expr):
        _eval(stmt.value, state)
        return
    if isinstance(stmt, ast.Assign):
        value = _eval(stmt.value, state)
        if len(stmt.targets) != 1:
            raise TypeError("chained assignment is not supported")
        _assign(stmt.targets[0], value, state)
        return
    if isinstance(stmt, ast.AnnAssign) and stmt.value is not None:
        _assign(stmt.target, _eval(stmt.value, state), state)
        return
    if isinstance(stmt, ast.AugAssign) and isinstance(stmt.target, ast.Name):
        current = state.env[stmt.target.id]
        updated = _apply_bin(type(stmt.op), current, _eval(stmt.value, state))
        state.env[stmt.target.id] = updated
        return
    if isinstance(stmt, ast.Return):
        value = None if stmt.value is None else _eval(stmt.value, state)
        raise ReturnSignal(value)
    if isinstance(stmt, ast.If):
        test = _eval(stmt.test, state)
        if isinstance(test, Linear):
            raise Nonlinear()
        branch = stmt.body if test else stmt.orelse
        for child in branch:
            _exec_stmt(child, state)
        return
    if isinstance(stmt, ast.For) and isinstance(stmt.target, ast.Name):
        iterable = _eval(stmt.iter, state)
        if not isinstance(iterable, (list, tuple, range, str)):
            raise TypeError("for loop iterable is not supported")
        for count, item in enumerate(iterable):
            if count > 1000:
                raise StepLimit()
            state.env[stmt.target.id] = item
            if stmt.target.id not in state.assigned:
                state.assigned.append(stmt.target.id)
            for child in stmt.body:
                _exec_stmt(child, state)
        return
    if isinstance(stmt, ast.Raise):
        if stmt.exc is None:
            raise RuntimeError("bare raise")
        exc = _eval(stmt.exc, state)
        if isinstance(exc, type) and issubclass(exc, BaseException):
            raise exc()
        if isinstance(exc, BaseException):
            raise exc
        raise TypeError("raise target is not an exception")
    if isinstance(stmt, ast.Try):
        try:
            for child in stmt.body:
                _exec_stmt(child, state)
        except ReturnSignal:
            raise
        except (StepLimit, Nonlinear):
            raise
        except Exception as exc:
            for handler in stmt.handlers:
                if _handler_matches(handler, exc, state):
                    if handler.name:
                        state.env[handler.name] = exc
                        state.assigned.append(handler.name)
                    for child in handler.body:
                        _exec_stmt(child, state)
                    return
            raise
        return
    raise TypeError(f"unsupported statement {type(stmt).__name__}")


def _handler_matches(handler: ast.ExceptHandler, exc: BaseException, state: _State) -> bool:
    if handler.type is None:
        return True
    expected = _eval(handler.type, state)
    return isinstance(expected, type) and isinstance(exc, expected)


def _assign(target: ast.AST, value: object, state: _State) -> None:
    if isinstance(target, ast.Name):
        state.env[target.id] = value
        if target.id not in state.assigned:
            state.assigned.append(target.id)
        return
    if isinstance(target, ast.Tuple) and isinstance(value, tuple) and len(target.elts) == len(value):
        for elt, item in zip(target.elts, value):
            _assign(elt, item, state)
        return
    raise TypeError("unsupported assignment target")


def _eval(node: ast.AST, state: _State) -> object:
    state.tick()
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name):
        if node.id in state.env:
            return state.env[node.id]
        raise NameError(f"name '{node.id}' is not defined")
    if isinstance(node, ast.BinOp):
        return _apply_bin(type(node.op), _eval(node.left, state), _eval(node.right, state))
    if isinstance(node, ast.UnaryOp):
        value = _eval(node.operand, state)
        if isinstance(value, Linear):
            raise Nonlinear()
        if isinstance(node.op, ast.Not):
            return not value
        if isinstance(node.op, ast.USub):
            return -value
        if isinstance(node.op, ast.UAdd):
            return +value
        raise TypeError("unsupported unary operator")
    if isinstance(node, ast.Compare):
        left = _eval(node.left, state)
        for op, comparator in zip(node.ops, node.comparators):
            right = _eval(comparator, state)
            if isinstance(left, Linear) or isinstance(right, Linear):
                raise Nonlinear()
            if not _CMPS[type(op)](left, right):
                return False
            left = right
        return True
    if isinstance(node, ast.BoolOp):
        if isinstance(node.op, ast.And):
            current: object = True
            for value_node in node.values:
                current = _eval(value_node, state)
                if isinstance(current, Linear):
                    raise Nonlinear()
                if not current:
                    return current
            return current
        current = False
        for value_node in node.values:
            current = _eval(value_node, state)
            if isinstance(current, Linear):
                raise Nonlinear()
            if current:
                return current
        return current
    if isinstance(node, ast.IfExp):
        test = _eval(node.test, state)
        if isinstance(test, Linear):
            raise Nonlinear()
        return _eval(node.body if test else node.orelse, state)
    if isinstance(node, ast.List):
        return [_eval(elt, state) for elt in node.elts]
    if isinstance(node, ast.Tuple):
        return tuple(_eval(elt, state) for elt in node.elts)
    if isinstance(node, ast.Dict):
        return {_eval(key, state): _eval(value, state) for key, value in zip(node.keys, node.values) if key is not None}
    if isinstance(node, ast.Subscript):
        value = _eval(node.value, state)
        if isinstance(value, Linear):
            raise Nonlinear()
        slice_node = node.slice
        if isinstance(slice_node, ast.Slice):
            lower = _eval(slice_node.lower, state) if slice_node.lower else None
            upper = _eval(slice_node.upper, state) if slice_node.upper else None
            step = _eval(slice_node.step, state) if slice_node.step else None
            return value[lower:upper:step]
        return value[_eval(slice_node, state)]
    if isinstance(node, ast.Attribute):
        value = _eval(node.value, state)
        if isinstance(value, Linear):
            raise Nonlinear()
        if isinstance(value, type(math)) and getattr(value, "__name__", "").split(".")[0] not in ALLOWED_STDLIB:
            raise AttributeError(node.attr)
        if node.attr.startswith("_"):
            raise AttributeError(node.attr)
        if not isinstance(value, (*SAFE_TYPES, type(math))):
            raise AttributeError(node.attr)
        return getattr(value, node.attr)
    if isinstance(node, ast.Call):
        func = _eval(node.func, state)
        if node.keywords or any(isinstance(arg, ast.Starred) for arg in node.args):
            raise TypeError("unsupported call syntax")
        args = [_eval(arg, state) for arg in node.args]
        if not _allowed_call(func):
            raise TypeError("call is not allowed")
        return func(*args)
    if isinstance(node, ast.ListComp) and len(node.generators) == 1 and not node.generators[0].ifs:
        generator = node.generators[0]
        if not isinstance(generator.target, ast.Name):
            raise TypeError("comprehension target is not supported")
        iterable = _eval(generator.iter, state)
        result = []
        for item in iterable:
            if len(result) > 1000:
                raise StepLimit()
            local = _State(env=dict(state.env), assigned=state.assigned)
            local.env[generator.target.id] = item
            result.append(_eval(node.elt, local))
        return result
    raise TypeError(f"unsupported expression {type(node).__name__}")


def _apply_bin(op_type: type, left: object, right: object) -> object:
    function = _BINOPS.get(op_type)
    if function is None:
        raise TypeError("unsupported operator")
    return function(left, right)


def _allowed_call(func: object) -> bool:
    if func in SAFE_BUILTINS.values():
        return True
    name = getattr(func, "__name__", "")
    if isinstance(name, str) and name.startswith("_"):
        return False
    module = getattr(func, "__module__", "")
    if module in ALLOWED_STDLIB:
        return True
    owner = getattr(func, "__self__", None)
    return isinstance(owner, SAFE_TYPES)


def find_function(tree: ast.AST, name: str) -> ast.FunctionDef | ast.AsyncFunctionDef | None:
    if not isinstance(tree, ast.Module):
        return None
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            return node
        if isinstance(node, ast.ClassDef):
            for child in node.body:
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)) and child.name == name:
                    return child
    return None


def copy_function(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> ast.FunctionDef | ast.AsyncFunctionDef:
    return copy.deepcopy(fn)
