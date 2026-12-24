# Verification and evidence model

## A status is a derived conclusion

A node or edge does not store a trusted, manually editable green flag. Its verification state is computed from:
1. the exact source commit being assessed;
2. the verification gates required for that claim;
3. evidence records emitted by trusted tools;
4. each evidence record's result and source commit.

The initial engine implements the deterministic core of this model. Production-grade evidence signing, CI identity, artifact retention, and policy profiles are planned follow-up work and are not claimed as implemented.

## Evidence record

Each evidence item has a kind, immutable reference, commit SHA, result, and optional tool identity. A passing unit test cannot satisfy an integration-test requirement. A failed current-commit gate makes the claim broken. Evidence from a different commit makes the claim stale. Missing gates keep it partial or unknown.

## Important limits

- A test only proves the assertions it executes.
- Static call graphs can miss reflection, dynamic dispatch, generated code, and runtime plugin loading.
- Runtime traces prove observed paths, not unobserved paths.
- A green edge does not imply every neighboring edge is green.
- A green node does not prove the whole feature is green.

The future ingestion layer must preserve these limits in its confidence and provenance fields.
