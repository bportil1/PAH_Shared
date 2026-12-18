# HDM-03 — Read-only hierarchical index and owner-paged navigation

**Scope:** Offline PAH_Shared generic navigation only; depends on applied HDM-00 and HDM-01. Compatible with the ML_Lab HDM-02 structured-cell reference shape. It does **not** install an ML_Lab owner resolver, register a PAH route, render a browser tree, or extract a subtree. Existing scalar `table-v1` behavior is unchanged.

## Public API

```python
from pah_shared import HierarchicalMatrixNavigator

navigator = HierarchicalMatrixNavigator(
    authorized_hdm01_document,
    expected_source=authorized_source_identity,
    resolve_children=trusted_owner_page_resolver,
)
cell = navigator.cell_root(row_id, column_id)
page = navigator.list_children(cell['node']['node']['id'], offset=0, limit=100)
summary = navigator.node_summary(page['items'][0]['node']['id'])
path = navigator.node_path(page['items'][0]['node']['id'])
node = navigator.resolve_node(page['items'][0]['node']['id'])
# A typed path can lazily fetch missing pages; not a string-splitting operation:
node = navigator.resolve_path(row_id, column_id, [{'index': 2}, {'key': 'attribute6'}, {'index': 0}])
```

An owner may construct this navigator from the opt-in HDM-02 inspection result's `hierarchical_matrix`. Its `children_ref`, `source_ref`, and any `child_matrix_ref.locator` are **opaque identifiers**, never paths or URLs for PAH_Shared to open. The owner must re-authorize source access and verify source revision on every resolver request; the callback is provided explicitly by a trusted caller and is not obtained from a document's arbitrary text. All navigation is synchronous and read-only. Callers that need async views should invoke it through their own authorized execution infrastructure.

## Owner child-page protocol

PAH_Shared sends one request per uncached page:

```json
{
  "schema": "pah-shared.hierarchical-children-request@1",
  "source": {"owner":"ML_Lab", "artifact_id":"example", "revision":"r1"},
  "matrix_id": "owner-matrix:r1",
  "cell": {"row_id":"row-1", "column_id":"events"},
  "parent_id": "events-root",
  "parent_path": [],
  "children_ref": "opaque-owner-token",
  "offset": 0,
  "limit": 2
}
```

The trusted owner returns **immediate** child descriptors only, in original array index or object insertion order:

```json
{
  "schema": "pah-shared.hierarchical-children-page@1",
  "source": {"owner":"ML_Lab", "artifact_id":"example", "revision":"r1"},
  "matrix_id": "owner-matrix:r1",
  "parent_id": "events-root",
  "children_ref": "opaque-owner-token",
  "offset": 0,
  "total": 4,
  "items": [
    {"position": 0, "node": {
      "id": "event-0", "parent_id": "events-root", "kind": "object",
      "segment": {"index": 0}, "child_count": 6, "children_ref": "opaque-event-0-children"
    }},
    {"position": 1, "node": {
      "id": "event-1", "parent_id": "events-root", "kind": "object",
      "segment": {"index": 1}, "child_count": 6, "children_ref": "opaque-event-1-children"
    }}
  ],
  "next_offset": 2
}
```

`limit` is **a requested page size**, not a hard total-node restriction. `offset` and `items[].position` refer to the absolute order under that parent. `total` may be omitted while unknown; `next_offset` must always be present and must equal `offset + len(items)` for a nonterminal page. Terminal pages use `next_offset: null`; the final count becomes known if it was previously unknown. Pages with missing positions, changed source/parent/child token, contradictory counts, duplicated IDs, duplicated structural keys, malformed node types, or inconsistent segments are rejected before modifying the in-memory index. Errors are raised as `HierarchicalNavigationError` with an explicit `code`, including `stale_page`, `invalid_page`, `conflicting_page`, `owner_error`, `unresolved_children`, `missing_child`, `unbound_cell`, and `unloaded_node`.

All returned node descriptors follow HDM-01; a node may have `children_ref` without its descendants being materialized. A root's `parent_id` is `null`. Node IDs are revision-bound identifiers, not the label or JSON Pointer. An object's member named `"0"` remains a string key, distinct from array index `0`. Breadcrumb text uses each node's **local** label; the pointer is escaped relative to the cell root. Empty object keys are valid, and `~`/`/` are escaped in JSON pointers. No automatic parsing of slash-delimited labels occurs.

## Read-only child-matrix handles

- `navigator.list_child_row_handles(array_node_id, offset=..., limit=...)` returns row handles identified by the original child node IDs and positions, **not** a materialized DataMatrix and not scientific samples.
- `navigator.child_matrix_reference(node_id)` returns a detached copy of the owner-verified `child_matrix_ref` and source path. It does not dereference another dataset or silently infer XML relations.
- `navigator.cell_root()` distinguishes explicitly **absent** cells from present JSON `null` roots, and from cells never bound in the reference.
- `navigator.resolve_node()` operates on loaded nodes only; for unloaded descendants use `resolve_path()` with typed segments and a trusted owner resolver. Array indexes are requested directly; object members are found by paged key search. The owner retains source authority.

## Performance, privacy and follow-on work

The index loads only HDM-01 reference metadata and the child pages explicitly requested; it never reparses an entire CSV, reads a path, contacts a service, or changes a source. Every new page is checked against the complete HDM-01 reference for safety; repeated validation scales with the number of loaded nodes, so the HDM-11 scale sprint should profile and optimize large navigation sessions before making interactive performance claims. No arbitrary total-node/depth ceiling is imposed by this contract, but Python runtime resources remain real. No UI, extraction/export, cross-matrix cycle follow-up or owner-side paging implementation is included.

## Offline validation

```bash
PYTHONPATH=src python -m pytest -q tests/test_hdm03_hierarchical_navigation.py \
    tests/test_hdm01_hierarchical_contract.py tests/test_hdm00_scalar_gate.py
```

The tests use original, synthetic offline JSON records with four end-of-program events. They exercise owner resolution through a local injected callback, not an ML_Lab production endpoint or PAH host. HDM-04 is the planned coordinated matrix/tree/detail UI; HDM-05/06 handle selection and lossless subtree extraction.
