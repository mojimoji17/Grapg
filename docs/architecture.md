# Architecture

## Initial product boundary

Grapg is an engineering-intelligence control plane, not an application-specific business backend. It consumes source repositories and build/test/runtime artifacts and produces a versioned graph plus explainable reports.

## Logical subsystems

1. **Ingestion adapters** — language ASTs, build manifests, API specs, DB migrations, test reports, OpenTelemetry.
2. **Canonical graph** — stable node identities and typed edges, with source locators and provenance.
3. **Evidence ledger** — commit-bound evidence and derived verification states.
4. **Analysis engine** — dependency traversal, blast radius, graph drift, architecture rules.
5. **Agent interface** — bounded context packets, query APIs, change passports.
6. **Presentation** — graph explorer and status views. UI is downstream of the evidence engine; it is never the source of truth.

## Design constraints

- Start with a modular monolith and clear internal interfaces.
- Keep ingestion adapters replaceable and isolated.
- Use deterministic core algorithms and fixtures.
- Do not select a graph database until measured scale/query patterns justify it.
- Keep raw evidence immutable; derived graph snapshots can be rebuilt.
- Record extractor version and confidence for inferred edges in future schema revisions.
