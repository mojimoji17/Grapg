"""Deterministic graph validation. No third-party runtime dependencies."""

from __future__ import annotations

import re
from typing import Any

from .model import Graph

_SHA = re.compile(r"^[0-9a-f]{7,64}$")
_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/-]*$")
_ALLOWED_EDGE_TYPES = {
    "calls", "imports", "reads", "writes", "emits", "consumes", "validates",
    "routes_to", "owns", "tests", "migrates", "depends_on", "observes",
}
_ALLOWED_RESULTS = {"passed", "failed", "informational"}


def validate(raw: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    if raw.get("schema_version") != "1.0.0":
        errors.append("schema_version must equal 1.0.0")
    commit = raw.get("source_commit")
    if commit is not None and (not isinstance(commit, str) or not _SHA.fullmatch(commit)):
        errors.append("source_commit must be null or a lowercase Git SHA (7-64 chars)")

    nodes = raw.get("nodes")
    edges = raw.get("edges")
    if not isinstance(nodes, list):
        errors.append("nodes must be an array")
        nodes = []
    if not isinstance(edges, list):
        errors.append("edges must be an array")
        edges = []

    node_ids: set[str] = set()
    for i, node in enumerate(nodes):
        p = f"nodes[{i}]"
        if not isinstance(node, dict):
            errors.append(f"{p} must be an object")
            continue
        node_id = node.get("id")
        if not isinstance(node_id, str) or not _ID.fullmatch(node_id):
            errors.append(f"{p}.id is invalid")
        elif node_id in node_ids:
            errors.append(f"duplicate node id: {node_id}")
        else:
            node_ids.add(node_id)
        for key in ("kind", "name"):
            if not isinstance(node.get(key), str) or not node[key].strip():
                errors.append(f"{p}.{key} must be a non-empty string")
        path = node.get("path")
        if path is not None and (
            not isinstance(path, str) or not path or path.startswith("/")
            or "\\" in path or any(part in {".", "..", ""} for part in path.split("/"))
        ):
            errors.append(f"{p}.path must be a normalized repository-relative path")
        _validate_verification(node.get("verification", {}), f"{p}.verification", commit, errors)

    edge_ids: set[str] = set()
    for i, edge in enumerate(edges):
        p = f"edges[{i}]"
        if not isinstance(edge, dict):
            errors.append(f"{p} must be an object")
            continue
        edge_id = edge.get("id")
        if not isinstance(edge_id, str) or not _ID.fullmatch(edge_id):
            errors.append(f"{p}.id is invalid")
        elif edge_id in edge_ids:
            errors.append(f"duplicate edge id: {edge_id}")
        else:
            edge_ids.add(edge_id)
        if edge.get("from") not in node_ids:
            errors.append(f"{p}.from references missing node {edge.get('from')!r}")
        if edge.get("to") not in node_ids:
            errors.append(f"{p}.to references missing node {edge.get('to')!r}")
        if edge.get("type") not in _ALLOWED_EDGE_TYPES:
            errors.append(f"{p}.type is unsupported: {edge.get('type')!r}")
        _validate_verification(edge.get("verification", {}), f"{p}.verification", commit, errors)
    return errors


def _validate_verification(raw: Any, prefix: str, source_commit: str | None,
                           errors: list[str]) -> None:
    if not isinstance(raw, dict):
        errors.append(f"{prefix} must be an object")
        return
    required = raw.get("required", [])
    evidence = raw.get("evidence", [])
    if not isinstance(required, list) or not all(isinstance(x, str) and x for x in required):
        errors.append(f"{prefix}.required must be an array of non-empty strings")
        return
    if len(required) != len(set(required)):
        errors.append(f"{prefix}.required contains duplicate evidence kinds")
    if not isinstance(evidence, list):
        errors.append(f"{prefix}.evidence must be an array")
        return
    for j, item in enumerate(evidence):
        ep = f"{prefix}.evidence[{j}]"
        if not isinstance(item, dict):
            errors.append(f"{ep} must be an object")
            continue
        for key in ("kind", "ref", "commit"):
            if not isinstance(item.get(key), str) or not item[key]:
                errors.append(f"{ep}.{key} must be a non-empty string")
        if item.get("commit") and not _SHA.fullmatch(item["commit"]):
            errors.append(f"{ep}.commit is not a valid lowercase Git SHA")
        if item.get("result") not in _ALLOWED_RESULTS:
            errors.append(f"{ep}.result must be one of {sorted(_ALLOWED_RESULTS)}")
        if source_commit and item.get("commit") == source_commit and item.get("kind") not in required:
            # Valid evidence can be retained for audit, but it cannot satisfy a gate.
            pass
