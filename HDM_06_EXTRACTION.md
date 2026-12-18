# HDM-06 — Detached hierarchical subtree extraction contract

**Scope:** PAH_Shared domain-neutral, versioned contract and the reusable viewer action. The scalar `table-v1` contract and previous HDM contracts are unchanged. No filesystem, network, persistence, or scientific transformation is performed in PAH_Shared.

`pah-shared.hierarchical-subtree-extract@1` is a detached JSON artifact containing:

- `source`, `matrix_id`, `cell`, and the exact HDM-05 `selection` for source lineage;
- `source_text_sha256`, `content_fingerprint`, `artifact_id`, and a distinct `derived_source`;
- ordered `roots[]`, each with `source_node_id`, typed `source_segments`, `extracted_root_id`, `label`, `kind`, `json_text`, and `content_sha256`;
- `scope: "detached_unpublished"`: an extract is **not** a registered working matrix or a published dataset.

The `json_text` field is intentionally **text**, not a decoded HTTP numeric value: JavaScript JSON numbers cannot safely represent every JSON integer or decimal lexeme. A whole-cell root carries the exact original source cell text. A descendant carries normalized JSON with the original number token spellings and array/object structure intact; whitespace and string escape spelling outside the selected root are not promised. Object insertion order is preserved by the current ML_Lab owner.

`make_hierarchical_extraction(selection, source_text_sha256=..., roots=...)` creates the portable envelope **only after** a trusted owner reauthorizes the selection. `validate_hierarchical_extraction(artifact, expected_selection=...)` checks the envelope shape, source and selection linkage, typed root JSON, content hashes, artifact hash, root identities, and derived identity. SHA-256 fingerprints are **integrity checks, not digital signatures**. Neither constructor nor validator grants source access.

The shared browser adds **Extract selected subtrees** when the application supplies an `extractSelection` owner callback and an `onExtracted` consumer. It sends the exact signed selection recipe, rechecks the returned identity, and never modifies the original matrix. Applications are responsible for verifying hashes during detached reopen, authorizing source reads, and storing artifacts if explicitly requested.

**Deferred:** derived DataMatrix row/column materialization (HDM-07), projection and partial branches (HDM-08), durable registry/import/export (HDM-09), lazy source streaming for extremely large cells (HDM-11). The current source parser's depth and numeric-range limitations still apply during original cell intake. A decoded inspector display may round a floating-point number, but the artifact's `json_text` retains its original numeric token and content checksum.
