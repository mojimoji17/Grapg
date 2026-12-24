"""Typed graph model and evidence-derived verification states."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class VerificationStatus(StrEnum):
    VERIFIED = "verified"
    PARTIAL = "partial"
    BROKEN = "broken"
    STALE = "stale"
    UNKNOWN = "unknown"


class EdgeType(StrEnum):
    CALLS = "calls"
    IMPORTS = "imports"
    READS = "reads"
    WRITES = "writes"
    EMITS = "emits"
    CONSUMES = "consumes"
    VALIDATES = "validates"
    ROUTES_TO = "routes_to"
    OWNS = "owns"
    TESTS = "tests"
    MIGRATES = "migrates"
    DEPENDS_ON = "depends_on"
    OBSERVES = "observes"


@dataclass(frozen=True)
class Evidence:
    kind: str
    ref: str
    commit: str
    result: str
    tool: str | None = None

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "Evidence":
        return cls(
            kind=value["kind"], ref=value["ref"], commit=value["commit"],
            result=value["result"], tool=value.get("tool"),
        )


@dataclass
class Verification:
    required: list[str] = field(default_factory=list)
    evidence: list[Evidence] = field(default_factory=list)

    def derive(self, source_commit: str | None) -> VerificationStatus:
        """Derive status; callers cannot supply a status string."""
        if not self.required:
            return VerificationStatus.UNKNOWN
        if not source_commit:
            return VerificationStatus.UNKNOWN
        relevant = [item for item in self.evidence if item.kind in self.required]
        if any(item.result == "failed" and item.commit == source_commit for item in relevant):
            return VerificationStatus.BROKEN
        if any(item.commit != source_commit for item in relevant):
            return VerificationStatus.STALE
        passed = {item.kind for item in relevant if item.result == "passed" and item.commit == source_commit}
        if all(kind in passed for kind in self.required):
            return VerificationStatus.VERIFIED
        if passed or relevant:
            return VerificationStatus.PARTIAL
        return VerificationStatus.UNKNOWN


@dataclass(frozen=True)
class Node:
    id: str
    kind: str
    name: str
    path: str | None = None
    symbol: str | None = None
    owner: str | None = None
    feature_id: str | None = None


@dataclass(frozen=True)
class Edge:
    id: str
    type: str
    source: str
    target: str
    criticality: str = "unknown"


@dataclass
class Graph:
    schema_version: str
    source_commit: str | None
    nodes: dict[str, Node]
    edges: dict[str, Edge]
    node_verification: dict[str, Verification] = field(default_factory=dict)
    edge_verification: dict[str, Verification] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "Graph":
        nodes = {item["id"]: Node(**item) for item in raw.get("nodes", [])}
        edges = {
            item["id"]: Edge(
                id=item["id"], type=item["type"], source=item["from"],
                target=item["to"], criticality=item.get("criticality", "unknown"),
            )
            for item in raw.get("edges", [])
        }
        node_verification = {
            item["id"]: _verification(item.get("verification", {}))
            for item in raw.get("nodes", [])
        }
        edge_verification = {
            item["id"]: _verification(item.get("verification", {}))
            for item in raw.get("edges", [])
        }
        return cls(raw["schema_version"], raw.get("source_commit"), nodes, edges,
                   node_verification, edge_verification)


def _verification(raw: dict[str, Any]) -> Verification:
    return Verification(
        required=list(raw.get("required", [])),
        evidence=[Evidence.from_dict(item) for item in raw.get("evidence", [])],
    )
