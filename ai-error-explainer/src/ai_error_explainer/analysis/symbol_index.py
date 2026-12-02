"""Index top-level functions and methods without executing the project."""

from __future__ import annotations

import ast
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Symbol:
    name: str
    file_path: Path
    lineno: int
    end_lineno: int
    kind: str


def index_symbols(files: list[Path]) -> list[Symbol]:
    symbols: list[Symbol] = []
    for path in files:
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except (OSError, SyntaxError, UnicodeError):
            continue
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                symbols.append(_symbol(path, node, "function"))
            elif isinstance(node, ast.ClassDef):
                for child in node.body:
                    if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        symbols.append(_symbol(path, child, "method"))
    return symbols


def module_names(files: list[Path], root: Path) -> set[str]:
    names: set[str] = set()
    for path in files:
        relative = path.relative_to(root)
        if relative.name == "__init__.py":
            if relative.parent != Path("."):
                names.add(relative.parent.name)
        else:
            names.add(path.stem)
    return names


def _symbol(path: Path, node: ast.AST, kind: str) -> Symbol:
    return Symbol(
        name=getattr(node, "name"),
        file_path=path,
        lineno=getattr(node, "lineno"),
        end_lineno=getattr(node, "end_lineno") or getattr(node, "lineno"),
        kind=kind,
    )
