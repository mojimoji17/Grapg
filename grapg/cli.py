"""Command-line interface."""

from __future__ import annotations

import argparse
import json
import sys

from .impact import calculate_impact\nfrom .context import build_context
from .indexer import build_snapshot, write_json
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
    index_cmd = sub.add_parser("index", help="index Python source files under a repository root")
    index_cmd.add_argument("root")
    index_cmd.add_argument("--output", default="graph/graph.json")
    index_cmd.add_argument("--diagnostics", default="graph/diagnostics.json")
    context_cmd = sub.add_parser("context", help="build a bounded agent context packet")
    context_cmd.add_argument("graph")
    selector = context_cmd.add_mutually_exclusive_group(required=True)
    selector.add_argument("--path")
    selector.add_argument("--symbol")
    selector.add_argument("--feature")
    context_cmd.add_argument("--hops", type=int, default=1)
    context_cmd.add_argument("--max-nodes", type=int, default=100)

    args = parser.parse_args(argv)
    try:
        if args.command == "index":
            snapshot, diagnostics = build_snapshot(args.root)
            write_json(args.output, snapshot)
            write_json(args.diagnostics, diagnostics)
            errors = validate(snapshot)
            if errors:
                print(json.dumps({"indexed": False, "errors": errors}, indent=2))
                return 1
            print(json.dumps({
                "indexed": True, "source_commit": snapshot["source_commit"],
                "files": diagnostics["summary"]["files_indexed"],
                "nodes": len(snapshot["nodes"]), "edges": len(snapshot["edges"]),
                "diagnostics": len(diagnostics["diagnostics"]),
                "graph": args.output, "diagnostics_file": args.diagnostics,
            }, indent=2))
            return 0
        raw = load_graph(args.graph)
        errors = validate(raw)
        if errors:
            print(json.dumps({"valid": False, "errors": errors}, indent=2))
            return 1
        if args.command == "validate":
            print(json.dumps({"valid": True, "nodes": len(raw["nodes"]), "edges": len(raw["edges"])}, indent=2))
            return 0
        if args.command == "context":
            packet = build_context(
                raw, path=args.path, symbol=args.symbol, feature=args.feature,
                hops=args.hops, max_nodes=args.max_nodes,
            )
            print(json.dumps(packet, indent=2))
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
