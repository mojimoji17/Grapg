"""Python AST indexer.

The adapter deliberately emits only statically resolvable facts. Dynamic dispatch,
reflection, monkey-patching and unresolved imports are diagnostics, never guessed edges.
"""

from __future__ import annotations

import ast
import hashlib
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

SKIP_DIRS = {".git", ".hg", ".svn", ".venv", "venv", "__pycache__", ".tox",
             ".mypy_cache", ".pytest_cache", "node_modules", "build", "dist", "site-packages"}


@dataclass
class IndexResult:
    nodes: list[dict[str, Any]] = field(default_factory=list)
    edges: list[dict[str, Any]] = field(default_factory=list)
    diagnostics: list[dict[str, Any]] = field(default_factory=list)
    files_indexed: int = 0


def _id(kind: str, value: str) -> str:
    # Human-readable stable prefix plus digest avoids path punctuation collisions.
    digest = hashlib.sha256(value.encode("utf-8")).hexdigest()[:16]
    return f"py:{kind}:{digest}"


def _verification() -> dict[str, Any]:
    return {"required": [], "evidence": []}


def _location(node: ast.AST) -> dict[str, int]:
    return {
        "start_line": int(getattr(node, "lineno", 1)),
        "start_column": int(getattr(node, "col_offset", 0)),
        "end_line": int(getattr(node, "end_lineno", getattr(node, "lineno", 1))),
        "end_column": int(getattr(node, "end_col_offset", getattr(node, "col_offset", 0))),
    }


def _module_name(relative: Path) -> str:
    parts = list(relative.with_suffix("").parts)
    if parts and parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def _iter_python_files(root: Path) -> Iterable[Path]:
    for current, dirs, names in os.walk(root):
        current_path = Path(current)
        dirs[:] = sorted(
            d for d in dirs
            if d not in SKIP_DIRS and not d.startswith(".")
            and not (current_path / d).is_symlink()
        )
        for name in sorted(names):
            candidate = current_path / name
            if name.endswith(".py") and not candidate.is_symlink():
                yield candidate


class _Definitions(ast.NodeVisitor):
    def __init__(self, relative: str, file_id: str):
        self.relative = relative
        self.file_id = file_id
        self.nodes: list[dict[str, Any]] = []
        self.edges: list[dict[str, Any]] = []
        self.functions: dict[str, str] = {}
        self.class_methods: dict[tuple[str, str], str] = {}
        self.scope: list[str] = []

    def _add_symbol(self, node: ast.AST, name: str, kind: str) -> str:
        qualified = ".".join([*self.scope, name])
        symbol_id = _id(kind, f"{self.relative}::{qualified}")
        self.nodes.append({
            "id": symbol_id, "kind": kind, "name": qualified,
            "path": self.relative, "symbol": qualified,
            "locator": _location(node), "verification": _verification(),
        })
        edge_id = _id("owns", f"{self.file_id}->{symbol_id}")
        self.edges.append({
            "id": edge_id, "type": "owns", "from": self.file_id, "to": symbol_id,
            "criticality": "normal", "verification": _verification(),
        })
        return symbol_id

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        class_id = self._add_symbol(node, node.name, "class")
        self.scope.append(node.name)
        for child in node.body:
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                method_id = self._add_symbol(child, child.name, "method")
                self.class_methods[(node.name, child.name)] = method_id
                self.scope.append(child.name)
                for nested in child.body:
                    self.visit(nested)
                self.scope.pop()
            else:
                self.visit(child)
        self.scope.pop()

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        symbol_id = self._add_symbol(node, node.name, "function")
        self.functions[node.name] = symbol_id
        self.scope.append(node.name)
        for child in node.body:
            self.visit(child)
        self.scope.pop()

    visit_AsyncFunctionDef = visit_FunctionDef


class _BoundNames(ast.NodeVisitor):
    """Collect names bound in one function scope without descending into child scopes."""

    def __init__(self) -> None:
        self.names: set[str] = set()
        self.function_defs: set[str] = set()

    def visit_Name(self, node: ast.Name) -> None:
        if isinstance(node.ctx, (ast.Store, ast.Del)):
            self.names.add(node.id)

    def visit_arg(self, node: ast.arg) -> None:
        self.names.add(node.arg)

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            self.names.add(alias.asname or alias.name.split(".")[0])

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        for alias in node.names:
            if alias.name != "*":
                self.names.add(alias.asname or alias.name)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self.names.add(node.name)
        self.function_defs.add(node.name)

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self.names.add(node.name)

    def visit_Lambda(self, node: ast.Lambda) -> None:
        return


def _function_bound_names(node: ast.FunctionDef | ast.AsyncFunctionDef) -> tuple[set[str], set[str]]:
    collector = _BoundNames()
    for argument in (*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs):
        collector.visit_arg(argument)
    if node.args.vararg:
        collector.visit_arg(node.args.vararg)
    if node.args.kwarg:
        collector.visit_arg(node.args.kwarg)
    for statement in node.body:
        collector.visit(statement)
    return collector.names, collector.function_defs


class _Calls(ast.NodeVisitor):
    def __init__(self, relative: str, caller_map: dict[int, str],
                 local_functions: dict[str, str], class_methods: dict[tuple[str, str], str], imported_symbols: dict[str, str] | None = None, imported_modules: dict[str, dict[str, str]] | None = None):
        self.relative = relative
        self.caller_map = caller_map
        self.local_functions = local_functions
        self.class_methods = class_methods
        self.imported_symbols = imported_symbols or {}
        self.imported_modules = imported_modules or {}
        self.scope: list[str] = []
        self.scope_bindings: list[set[str]] = []
        self.scope_function_defs: list[set[str]] = []
        self.class_scope: list[str] = []
        self.edges: list[dict[str, Any]] = []
        self.diagnostics: list[dict[str, Any]] = []

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self.scope.append(node.name)
        bound_names, function_defs = _function_bound_names(node)
        self.scope_bindings.append(bound_names)
        self.scope_function_defs.append(function_defs)
        for child in node.body:
            self.visit(child)
        self.scope_function_defs.pop()
        self.scope_bindings.pop()
        self.scope.pop()

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self.scope.append(node.name)
        self.class_scope.append(node.name)
        for child in node.body:
            self.visit(child)
        self.class_scope.pop()
        self.scope.pop()

    def _is_shadowed(self, name: str) -> bool:
        return any(name in bindings for bindings in reversed(self.scope_bindings))

    def visit_Call(self, node: ast.Call) -> None:
        caller = self.caller_map.get(id(node))
        target_name: str | None = None
        target: str | None = None
        if isinstance(node.func, ast.Name):
            target_name = node.func.id
            if self._is_shadowed(target_name):
                if any(target_name in definitions for definitions in reversed(self.scope_function_defs)):
                    target = self.local_functions.get(target_name)
            else:
                target = self.local_functions.get(target_name) or self.imported_symbols.get(target_name)
        elif isinstance(node.func, ast.Attribute):
            target_name = node.func.attr
            if isinstance(node.func.value, ast.Name):
                receiver = node.func.value.id
                if receiver == "self" and self.class_scope:
                    target = self.class_methods.get((self.class_scope[-1], target_name))
                elif receiver in self.imported_modules:
                    target = self.imported_modules[receiver].get(target_name)
        if caller and target and caller != target:
            edge_seed = f"{caller}->{target}:{getattr(node, 'lineno', 0)}"
            self.edges.append({
                "id": _id("calls", edge_seed), "type": "calls",
                "from": caller, "to": target, "criticality": "unknown",
                "locator": _location(node), "verification": _verification(),
            })
        elif caller and target_name:
            self.diagnostics.append({
                "code": "CALL_NOT_RESOLVED", "path": self.relative,
                "line": getattr(node, "lineno", None), "symbol": target_name,
                "message": "Call target is dynamic, external, imported, or outside the supported resolver.",
            })
        self.generic_visit(node)


def index_python(root: str | Path) -> IndexResult:
    root = Path(root).resolve()
    if not root.is_dir():
        raise NotADirectoryError(root)

    result = IndexResult()
    parsed: list[tuple[Path, str, ast.Module, str]] = []
    module_to_file: dict[str, str] = {}

    for file_path in _iter_python_files(root):
        relative_path = file_path.relative_to(root)
        relative = relative_path.as_posix()
        file_id = _id("file", relative)
        result.files_indexed += 1
        result.nodes.append({
            "id": file_id, "kind": "file", "name": relative, "path": relative,
            "verification": _verification(),
        })
        try:
            source = file_path.read_text(encoding="utf-8")
            tree = ast.parse(source, filename=relative, type_comments=True)
        except (UnicodeDecodeError, SyntaxError) as exc:
            result.diagnostics.append({
                "code": "PYTHON_PARSE_ERROR", "path": relative,
                "line": getattr(exc, "lineno", None), "message": str(exc),
            })
            continue
        module = _module_name(relative_path)
        if module:
            module_to_file[module] = file_id
        parsed.append((file_path, relative, tree, file_id))

    definitions_by_path = {}
    module_symbols = {}
    for _file_path, relative, tree, file_id in parsed:
        definitions = _Definitions(relative, file_id)
        definitions.visit(tree)
        definitions_by_path[relative] = definitions
        module_symbols[_module_name(Path(relative))] = definitions.functions
        result.nodes.extend(definitions.nodes)
        result.edges.extend(definitions.edges)

    for file_path, relative, tree, file_id in parsed:
        definitions = definitions_by_path[relative]

        # Associate calls with the exact enclosing symbol. Nested functions are
        # functions, not methods merely because they are declared inside a method.
        caller_map: dict[int, str] = {}
        scope_names: list[str] = []
        function_ids: list[str] = []
        class_function_depths: list[int] = []

        class CallerMap(ast.NodeVisitor):
            def visit_ClassDef(self, node: ast.ClassDef) -> None:
                scope_names.append(node.name)
                class_function_depths.append(len(function_ids))
                for child in node.body:
                    self.visit(child)
                class_function_depths.pop()
                scope_names.pop()

            def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
                is_direct_method = bool(class_function_depths) and (
                    len(function_ids) == class_function_depths[-1]
                )
                kind = "method" if is_direct_method else "function"
                qualified = ".".join([*scope_names, node.name])
                symbol_id = _id(kind, f"{relative}::{qualified}")
                function_ids.append(symbol_id)
                scope_names.append(node.name)
                for child in node.body:
                    self.visit(child)
                scope_names.pop()
                function_ids.pop()

            visit_AsyncFunctionDef = visit_FunctionDef

            def visit_Call(self, node: ast.Call) -> None:
                if function_ids:
                    caller_map[id(node)] = function_ids[-1]
                self.generic_visit(node)

        CallerMap().visit(tree)
        imported_symbols = {}
        imported_modules = {}
        for import_node in ast.walk(tree):
            if isinstance(import_node, ast.Import):
                for alias in import_node.names:
                    module_name = alias.name
                    if module_name in module_symbols:
                        imported_modules[alias.asname or module_name.split('.')[0]] = module_symbols[module_name]
            elif isinstance(import_node, ast.ImportFrom):
                base = import_node.module or ''
                if import_node.level:
                    current = _module_name(Path(relative))
                    package = current if Path(relative).name == '__init__.py' else current.rpartition('.')[0]
                    parts = package.split('.') if package else []
                    keep = max(0, len(parts) - import_node.level + 1)
                    base = '.'.join([*parts[:keep], base] if base else parts[:keep])
                for alias in import_node.names:
                    target = module_symbols.get(base, {}).get(alias.name)
                    if target:
                        imported_symbols[alias.asname or alias.name] = target
                    submodule = '.'.join(part for part in (base, alias.name) if part)
                    if submodule in module_symbols:
                        imported_modules[alias.asname or alias.name] = module_symbols[submodule]
        calls = _Calls(relative, caller_map, definitions.functions, definitions.class_methods, imported_symbols, imported_modules)
        calls.visit(tree)
        result.edges.extend(calls.edges)
        result.diagnostics.extend(calls.diagnostics)

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                imported = [node.module] if node.module else []
            else:
                continue
            for module in imported:
                resolved_module = module
                if isinstance(node, ast.ImportFrom) and node.level:
                    current_module = _module_name(Path(relative))
                    package = current_module if Path(relative).name == "__init__.py" else current_module.rpartition(".")[0]
                    package_parts = package.split(".") if package else []
                    keep = max(0, len(package_parts) - node.level + 1)
                    base = package_parts[:keep]
                    resolved_module = ".".join([*base, module] if module else base)
                target_id = module_to_file.get(resolved_module)
                if target_id:
                    result.edges.append({
                        "id": _id("imports", f"{file_id}->{target_id}:{getattr(node, 'lineno', 0)}"),
                        "type": "imports", "from": file_id, "to": target_id,
                        "criticality": "normal", "locator": _location(node),
                        "verification": _verification(),
                    })
                else:
                    result.diagnostics.append({
                        "code": "IMPORT_NOT_RESOLVED", "path": relative,
                        "line": getattr(node, "lineno", None), "symbol": module,
                        "message": "Import is external, namespace-based, or not resolved to an indexed Python file.",
                    })

    result.nodes.sort(key=lambda item: item["id"])
    result.edges.sort(key=lambda item: item["id"])
    result.diagnostics.sort(key=lambda item: (
        item.get("path", ""), item.get("line") or 0, item["code"], item.get("symbol", "")
    ))
    return result
