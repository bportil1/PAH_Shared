# HDM-07 — Hierarchical Child DataMatrix

**Status:** Implemented as a strictly local, read-only temporary projection and explicitly complete in-memory materialization. No persisted dataset registration, filesystem access, network access, or scalar `table-v1` contract migration.

## Reusable interfaces

- `pah_shared.make_hierarchical_child_matrix(extraction, root_index=N, offset=0, limit=40)` yields `pah-shared.hierarchical-child-datamatrix@1` with `scope=read_only_window`. `columns` are the ordered union of *all* record attributes, not just the current page. `rows` contain only that window.
- `pah_shared.make_hierarchical_child_matrix(extraction, root_index=N)` explicitly yields the same schema with `scope=temporary_complete`, materializing all rows in memory, with `registered=false`. This does **not** register or export a project dataset.
- `pah_shared.locate_hierarchical_child_cell(...)` checks the extraction fingerprint and exact source revision, row segment, row ID, column key and column ID, then resolves that cell from the trusted extracted root rather than client-supplied values.
- `hierarchical_child_matrix_viewer.mjs` exports `mountHierarchicalChildMatrixViewer(root, {preview, materialize, inspectCell})` for the shared read-only table, paging, explicit complete materialization and independent drill-down.

## Accepted record shapes

- Array of objects: one row per array element, preserving positions.
- Object whose values are objects: one row per keyed record, preserving property insertion order.
- A single JSON object: one derived row containing that object's attributes, with a synthetic local row segment but *original provenance pointing to the actual object*. An object with exclusively object-valued attributes is recognized as a keyed collection; an explicit shape chooser may be added in a later sprint if needed.
- Empty arrays and empty objects are representable; arrays mixing records and non-record values are refused with diagnostics instead of silently dropping entries.

## Cell value semantics

The child matrix does not claim to be a scalar `table-v1` snapshot. Every projected cell is `{state:'absent'}` or `{state:'present',kind,json_text,segments}`. `null`, empty string, and missing are distinguishable. JSON numbers keep their original lexical text even beyond JavaScript's safe integer range. Nested `object` and `array` cells additionally carry `structured_ref` with derived matrix source, row/column identities, and the extracted root's typed path. IDs are deterministic hashes of parent extraction and structure, not display labels. Parent original source ID, row/cell, selected root path and content fingerprints remain in the `provenance` section; a complete matrix can be re-generated from the detached extraction without the original file.

## Non-goals (HDM-08/09/11)

No projection filtering or field selection, no project dataset registration, no durable storage, no scalarizing nested data, no table-v1 export, and no claim of bounded-memory full materialization. Page sizes are user/viewer choices, not dataset ceilings. Work on huge roots can consume substantial memory; future HDM-11 improves lazy source-backed projection. Hashes are integrity checks, not authentication signatures.
