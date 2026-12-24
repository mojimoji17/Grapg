# Grapg — Living Software Nervous System

Grapg is an evidence-driven engineering intelligence system. It builds and validates a typed graph of software structure, behavior, data lineage, contracts, tests, and runtime observations so engineers and coding agents can navigate a codebase without blindly reading the entire repository.

**This repository is the product.** It starts empty by design. The initial graph is empty; no source nodes or verified edges are fabricated.

## Non-negotiable guarantees

- A green state is computed from evidence; it cannot be set by an agent's prose.
- Evidence is bound to an exact Git commit and becomes stale when its source changes.
- Unknown is a first-class state, never silently treated as success.
- Edges are typed and independently verifiable.
- Every graph edge must resolve to real graph nodes.
- Impact analysis is explainable: it returns the dependency path, not just a score.
- Static analysis, tests, contracts, and runtime traces prove different things; evidence types are not interchangeable.

## Current implementation

The first executable slice provides:
- a versioned graph model and strict validation;
- commit-bound evidence and derived verification status;
- directed, typed dependency traversal and change-impact reports;
- a CLI for indexing, validation, bounded agent-context retrieval, and impact analysis;\n- deterministic unit and fixture tests;
- CI that validates the graph and runs the tests.

Additional language/framework extractors, cross-module semantic resolution, database lineage, API/event contract parsers, runtime trace ingestion, and richer agent query APIs are subsequent implementation stages. They will be added against detected real stacks, not guessed.

## Requirements

Python 3.11+. Runtime uses only the standard library.

## Quick start

```bash
python -m grapg index /path/to/your/repository --output graph/graph.json --diagnostics graph/diagnostics.json
python -m grapg validate graph/graph.json
python -m grapg context graph/graph.json --path grapg/cli.py --hops 2
python -m grapg impact graph/graph.json --changed py:file:YOUR_NODE_ID
python -m unittest discover -s tests -v
```

The bootstrap graph intentionally contains zero nodes and zero edges. To index a Python repository, run the `index` command. The first adapter extracts file nodes, class/function/method symbols, file ownership edges, statically resolvable same-file calls, and imports resolvable to indexed Python files. Unresolved calls/imports are written to a separate diagnostics artifact rather than fabricated as edges. The adapter is intentionally conservative and does not yet claim full Python semantic resolution.

## Verification semantics

- `verified`: all required evidence gates for the claim passed on the graph's exact source commit.
- `partial`: some required gates passed, but required evidence is missing.
- `broken`: a required gate failed or a graph invariant is violated.
- `stale`: evidence belongs to a different source commit.
- `unknown`: no adequate evidence exists.

See [docs/verification-model.md](docs/verification-model.md), [docs/architecture.md](docs/architecture.md), and [docs/roadmap.md](docs/roadmap.md).
