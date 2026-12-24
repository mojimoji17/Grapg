"""Command-line interface."""

from __future__ import annotations

import argparse
import json
import sys

from .impact import calculate_impact
from .io import load_graph
from .model import Graph
from .validation import validate


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="grapg", description="Evidence-driven software graph")
    sub = parser.add_subparsers(dest="command", required=True)
    validate_cmd = sub.add_parser("validate", help="validate graph structure and evidence")
    validate_cmd.add_argument("graph")
    impact_cmd = sub.add_parser("impact", help="calculate explainable change impact")
    impact_cmd.add_argument("graph")
    impact_cmd.add_argument("--changed", action="append", required=True)
    impact_cmd.add_argument("--direction", choices=["upstream", "downstream", "both"], default="both")
    impact_cmd.add_argument("--max-depth", type=int)

    args = parser.parse_args(argv)
    try:
        raw = load_graph(args.graph)
        errors = validate(raw)
        if errors:
            print(json.dumps({"valid": False, "errors": errors}, indent=2))
            return 1
        if args.command == "validate":
            print(json.dumps({"valid": True, "nodes": len(raw["nodes"]), "edges": len(raw["edges"])}, indent=2))
            return 0
        graph = Graph.from_dict(raw)
        results = calculate_impact(graph, set(args.changed), args.direction, args.max_depth)
        print(json.dumps([
            {"node_id": item.node_id, "distance": item.distance, "via_edges": list(item.via_edges)}
            for item in results
        ], indent=2))
        return 0
    except (OSError, json.JSONDecodeError, ValueError, KeyError) as exc:
        print(f"grapg: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
