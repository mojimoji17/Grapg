# Roadmap and acceptance gates

Each phase must ship code, tests, reproducible commands, and an acceptance report. A phase is not complete because its documentation exists.

## 0 — Core graph engine (current slice)
- [x] Typed graph model
- [x] Structural validation and dangling-edge detection
- [x] Commit-bound evidence status derivation
- [x] Explainable upstream/downstream impact traversal
- [x] CLI and deterministic unit tests
- [ ] Execute CI on GitHub and record the run URL/result

## 1 — Repository discovery and source indexing
- [ ] Detect languages, frameworks, package managers, build/test commands
- [ ] Extract files, modules, symbols, imports, calls, routes and dependency injection
- [ ] Stable symbol IDs and exact source locators
- [ ] Dynamic/unresolved edges represented as unknown with confidence, not guessed
- Acceptance: fixture repositories for every supported language; deterministic graph snapshots; incremental indexing tests.

## 2 — Data and contract lineage
- [ ] OpenAPI and AsyncAPI ingestion
- [ ] Database schema and migration ingestion
- [ ] ORM/query read-write lineage
- [ ] Event producer-consumer mapping
- Acceptance: contract compatibility fixtures and migration lineage tests.

## 3 — Test and verification graph
- [ ] JUnit, pytest, Jest/Vitest and other detected test report adapters
- [ ] Test-to-symbol/behavior mapping
- [ ] Required-gate policy engine
- [ ] Evidence provenance, immutable run identity and retention
- Acceptance: mutation fixtures prove that breaking a contract or test invalidates the right edges only.

## 4 — Agent navigation and change passport
- [ ] Query by feature, bug signature, symbol, endpoint, event, table and trace ID
- [ ] Ranked code candidates with explanations
- [ ] Context packet and bounded graph expansion
- [ ] PR change passport
- Acceptance: benchmark tasks show reduced irrelevant files read without missed known dependencies.

## 5 — Runtime correlation and drift
- [ ] OpenTelemetry trace/span ingestion
- [ ] Runtime-observed edge correlation
- [ ] Static-vs-runtime drift and confidence
- [ ] Redaction and sensitive-data controls
- Acceptance: reproducible integration environment with seeded traces and expected graph deltas.

## 6 — Security, performance and release intelligence
- [ ] Permission and trust-boundary graph
- [ ] Query/critical-path performance graph
- [ ] Migration/release dependency graph
- [ ] SLO and deployment evidence
- Acceptance: seeded security/performance/release regressions produce explainable alerts.

## Definition of done for every feature

- Tests cover normal, boundary, and failure paths.
- Evidence is tied to the tested commit.
- Failure is visible and reproducible.
- Graph updates are deterministic or explain nondeterminism.
- Documentation identifies limitations and unsupported cases.
- CI blocks invalid graph structure and mandatory policy violations.
