"""Explainable dependency and blast-radius traversal."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass

from .model import Graph


@dataclass(frozen=True)
class Impact:
    node_id: str
    distance: int
    via_edges: tuple[str, ...]


def calculate_impact(graph: Graph, changed: set[str], direction: str = "both",
                     max_depth: int | None = None) -> list[Impact]:
    """Return reachable nodes and exact edge paths from changed nodes.

    'downstream' follows source -> target; 'upstream' follows target -> source.
    'both' follows either direction. Changed nodes are included at distance zero.
    """
    if direction not in {"upstream", "downstream", "both"}:
        raise ValueError("direction must be upstream, downstream, or both")
    missing = changed - graph.nodes.keys()
    if missing:
        raise ValueError(f"unknown changed node(s): {', '.join(sorted(missing))}")

    adjacency: dict[str, list[tuple[str, str]]] = {node_id: [] for node_id in graph.nodes}
    for edge in graph.edges.values():
        if direction in {"downstream", "both"}:
            adjacency[edge.source].append((edge.target, edge.id))
        if direction in {"upstream", "both"}:
            adjacency[edge.target].append((edge.source, edge.id))

    queue = deque((node_id, 0, ()) for node_id in sorted(changed))
    best: dict[str, Impact] = {}
    while queue:
        current, depth, path = queue.popleft()
        candidate = Impact(current, depth, path)
        if current in best and best[current].distance <= depth:
            continue
        best[current] = candidate
        if max_depth is not None and depth >= max_depth:
            continue
        for neighbor, edge_id in sorted(adjacency[current]):
            if neighbor not in best:
                queue.append((neighbor, depth + 1, path + (edge_id,)))
    return sorted(best.values(), key=lambda item: (item.distance, item.node_id))
