# HDM-01 — Versioned Hierarchical DataMatrix Reference Contract

**Status:** Offline Python schema, validator and identity/path helpers implemented. No file ingestion, owner resolver, interactive hierarchy browser, subtree extraction, or live PAH integration is claimed. **Requires HDM-00 applied first** when using the incremental patch.

## Scope and API

New standalone `pah_shared.hierarchical_matrix` module; public exports in `pah_shared`:

- `HIERARCHICAL_DATAMATRIX_SCHEMA = "pah-shared.hierarchical-datamatrix@1"`
- `HierarchicalMatrixContractError`
- `validate_hierarchical_matrix(document, *, expected_source=None)`
- `hierarchical_node_path(document, node_id)`
- `HIERARCHICAL_NODE_KINDS`

`pah_shared.table_view` and its scalar `schema_version: "1.0"` remain unchanged. Do **not** place lists, dicts or schema handles in table-v1 `row.values`. Treat this document as a separate structured-cell reference alongside the underlying owner-held matrix. The owning module controls data access, original text, authentication, mutation and persistence. `source_ref`, `children_ref` and `child_matrix_ref.locator` are opaque owner-defined tokens, **not instructions** for PAH_Shared to read a path, make a web request, or open another repository.

## Contract outline

```json
{
  "schema": "pah-shared.hierarchical-datamatrix@1",
  "source": {"owner": "ML_Lab", "artifact_id": "example", "revision": "r1"},
  "matrix_id": "original-table",
  "cells": [
    {"row_id": "row-1", "column_id": "program-events", "state": "present",
     "root_id": "events-root", "source_ref": "opaque-owner-cell-reference"},
    {"row_id": "row-2", "column_id": "program-events", "state": "absent"},
    {"row_id": "row-3", "column_id": "program-events", "state": "present",
     "root_id": "explicit-null", "source_ref": "opaque-null-reference"}
  ],
  "nodes": [
    {"id": "events-root", "parent_id": null, "kind": "array", "label": "program-events",
     "child_count": 4, "children_ref": "opaque-owner-children-reference"},
    {"id": "explicit-null", "parent_id": null, "kind": "null", "inline_value": null}
  ]
}
```

No whole-tree materialization is required. A container may be represented only by its root and its `children_ref`; the owning module provides actual descendants later. A container without `children_ref` must state a `child_count` consistent with all included child descriptors. `child_count` is a **count**, not a truncation or processing limit. Explicit absent cells have no root; explicit null values have a `null` root. Cells not listed in this metadata document are *unbound/unknown*, not implicitly absent.

For included descendants, supply a unique `id`, `parent_id`, and typed `segment`: `{ "key": "attribute6" }` under an object or `{ "index": 3 }` under an array. Default display labels use only the local segment (not the whole slash/path). A consumer may supply a semantic display label (e.g. `eop3`) while identity/path remain based on the source occurrence and typed structural segments. Keys may be empty and may include `/`, `~` or digits. A path helper emits both the type-preserving segment list and an escaped JSON Pointer relative to the **cell root**. Strings resembling filesystem paths and slash-delimited column titles do not define structure.

`inline_value` is optional for scalar descriptors and must be a type-matched JSON scalar. Use owner references instead of inline values when preserving numeric precision beyond interoperable JSON numbers. Compound objects and arrays stay owner-held; no uncontrolled deep JSON copying is needed. Child matrices can be represented on containers by:

```json
"child_matrix_ref": {
  "source": {"owner": "ML_Lab", "artifact_id": "verified-child-table", "revision": "r2"},
  "matrix_id": "child-matrix", "locator": "opaque-owner-relation-reference"
}
```

Direct self-references are rejected. Cross-document reference authorization, revision checking, relation verification, and detection of *indirect cross-matrix cycles* are the owner's responsibility when resolving the token; an HDM-01 validator cannot verify a dataset it has not been given. Intra-document missing parents, cycles, duplicate identities/occurrences, invalid array positions, invalid scalar types, inconsistent child counts and stale/foreign **supplied expected source** are rejected. No I/O occurs.

## Follow-on sprint boundaries

- **HDM-02 (ML_Lab):** opt-in JSON cell parsing, original payload retention, source binding, owner reference resolution; do not infer or repair malformed JSON automatically.
- **HDM-03 (PAH_Shared):** independently versioned paged child-list and lazy lookup/navigation protocol. The HDM-01 `nodes` inventory requires any *included* node's parent to be included; it is not yet a page API.
- **HDM-04–08:** UI, subtree selection, extraction and derived-matrix materialization. No extraction is performed by this sprint.

## Offline acceptance

```bash
PYTHONPATH=src python -m pytest -q tests/test_hdm01_hierarchical_contract.py tests/test_hdm00_scalar_gate.py tests/test_table_view.py tests/test_matrix_working.py tests/test_matrix_delimited.py
node --test tests/test_hierarchy_adapter.mjs tests/test_table_view.mjs
```

All source/revision strings in fixtures are synthetic. No source or network outside the supplied checkout is used. No arbitrary node or logical nesting depth ceiling is imposed by the contract. Resource limits of the process remain real; owner-backed paging is required for very large trees.
