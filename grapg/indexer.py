"""Repository indexing orchestration and deterministic snapshot serialization."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

from .indexers.python_ast import index_python


def git_commit(root: Path) -> str | None:
    try:
        completed = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "HEAD"],
            check=True, capture_output=True, text=True, timeout=5,
        )
        value = completed.stdout.strip()
        return value if len(value) == 40 else None
    except (OSError, subprocess.SubprocessError):
        return None


def build_snapshot(root: str | Path) -> tuple[dict[str, Any], dict[str, Any]]:
    root = Path(root).resolve()
    indexed = index_python(root)
    snapshot = {
        "schema_version": "1.0.0",
        "source_commit": git_commit(root),
        "generator": {"name": "grapg-python-ast", "version": "0.1.0"},
        "nodes": indexed.nodes,
        "edges": indexed.edges,
    }
    diagnostics = {
        "schema_version": "1.0.0",
        "source_commit": snapshot["source_commit"],
        "summary": {
            "files_indexed": indexed.files_indexed,
            "nodes": len(indexed.nodes),
            "edges": len(indexed.edges),
            "diagnostics": len(indexed.diagnostics),
        },
        "diagnostics": indexed.diagnostics,
    }
    return snapshot, diagnostics


def write_json(path: str | Path, value: dict[str, Any]) -> None:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(destination.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    temporary.replace(destination)
