"""Bounded, explainable context packets for coding agents."""

from __future__ import annotations

from collections import deque
from typing import Any

from .model import Graph, VerificationStatus


def build_context(raw: dict[str, Any], *, path: str | None = None,
                  symbol: str | None = None, feature: str | None = None,
                  hops: int = 1, max_nodes: int = 100) -> dict[str, Any]:
    if sum(value is not None for value in (path, symbol, feature)) != 1:
        raise ValueError("provide exactly one of path, symbol, or feature")
    if hops < 0:
        raise ValueError("hops must be zero or greater")
    if max_nodes < 1:
        raise ValueError("max_nodes must be at least one")

    graph = Graph.from_dict(raw)
    if path is not None:
        matched = {n.id for n in graph.nodes.values() if n.path == path}
        query = {"path": path}
    elif symbol is not None:
        matched = {
            n.id for n in graph.nodes.values()
            if n.symbol == symbol or n.name == symbol
        }
        query = {"symbol": symbol}
    else:
        matched = {n.id for n in graph.nodes.values() if n.feature_id == feature}
        query = {"feature": feature}

    adjacency: dict[str, list[tuple[str, str]]] = {node_id: [] for node_id in graph.nodes}
    for edge in graph.edges.values():
        adjacency[edge.source].append((edge.target, edge.id))
        adjacency[edge.target].append((edge.source, edge.id))
    for neighbors in adjacency.values():
        neighbors.sort()

    queue = deque((node_id, 0) for node_id in sorted(matched))
    distances: dict[str, int] = {}
    selected_edges: set[str] = set()
    truncated = False
    while queue:
        current, depth = queue.popleft()
        if current in distances:
            continue
        if len(distances) >= max_nodes:
            truncated = True
            break
        distances[current] = depth
        if depth >= hops:
            continue
        for neighbor, edge_id in adjacency[current]:
            selected_edges.add(edge_id)
            if neighbor not in distances:
                queue.append((neighbor, depth + 1))

    nodes_out = []
    for node_id in sorted(distances):
        node = graph.nodes[node_id]
        verification = graph.node_verification.get(node_id)
        status = verification.derive(graph.source_commit) if verification else VerificationStatus.UNKNOWN
        nodes_out.append({
            "id": node.id, "kind": node.kind, "name": node.name,
            "path": node.path, "symbol": node.symbol, "locator": node.locator,
            "feature_id": node.feature_id, "verification": status.value,
            "distance": distances[node_id],
        })

    edges_out = []
    for edge_id in sorted(selected_edges):
        edge = graph.edges[edge_id]
        if edge.source in distances and edge.target in distances:
            verification = graph.edge_verification.get(edge_id)
            status = verification.derive(graph.source_commit) if verification else VerificationStatus.UNKNOWN
            edges_out.append({
                "id": edge.id, "type": edge.type, "from": edge.source, "to": edge.target,
                "locator": edge.locator, "confidence": edge.confidence,
                "verification": status.value,
            })

    return {
        "source_commit": graph.source_commit,
        "query": query,
        "matched_node_ids": sorted(matched),
        "nodes": nodes_out,
        "edges": edges_out,
        "truncated": truncated,
        "limits": {"hops": hops, "max_nodes": max_nodes},
    }
