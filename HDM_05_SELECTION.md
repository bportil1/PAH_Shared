# HDM-05 — Stable hierarchical selection recipe (PAH_Shared)

**Scope:** owner-neutral, read-only selection definition, validation, and shared viewer controls. The original `table-v1` and HDM-01/03 contracts are unchanged.

`pah-shared.hierarchical-selection@1`:

```json
{
  "schema": "pah-shared.hierarchical-selection@1",
  "source": {"owner": "ml_lab", "artifact_id": "...", "revision": "..."},
  "matrix_id": "...",
  "cell": {"row_id": "...", "column_id": "..."},
  "mode": "complete_subtree",
  "roots": [
    {"node_id": "...", "segments": [{"index": 2}]}
  ]
}
```

- `roots` are ordered, unique, disjoint structural paths within **one selected source cell**. Empty `segments` represents the entire cell. Paths use typed `key` and `index` segments, not display labels or slash-string inference. Property keys (including `""`, `/` and `~`) remain literal.
- Selecting an ancestor and one of its descendants, or selecting the same path twice, is an explicit error; nothing is deduplicated silently. Multiple distinct sibling roots are supported.
- A recipe is a **claim**, not authorization. The owning module must reauthorize the source/row/column, verify the revision, resolve every node path, and recompute every selected `node_id`. `validate_hierarchical_selection` checks the portable shape and optional expected bindings; it cannot authorize files or prove a node exists.
- The shared viewer adds **Select current subtree**, **Remove current subtree**, **Clear selection** and **Preview selected**. A selection survives changing the active inspected descendant but resets when opening a new matrix cell. It does not edit matrix values, start a transformation, create a dataset, or publish an extract.
- `pah-shared.hierarchical-selection-preview@1` is a source-bound owner response with inclusion/exclusion counts, exact null counts, and paginated samples of node identities. The viewer validates its source, matrix, cell, and original recipe before showing it.
- No total-node, record, or nesting ceiling was added. Sample pages are bounded by caller-selected page size. Full-cell counting currently depends on the owner parsing the entire selected cell; stream/lazy tuning is HDM-11.

**Not part of this sprint:** lossless subtree extraction or re-rooting (HDM-06); materialized child DataMatrices (HDM-07); partial branch projection (HDM-08); standalone persistence or publication (HDM-09). HTML/browser and PAH runtime integration require separate live acceptance.
