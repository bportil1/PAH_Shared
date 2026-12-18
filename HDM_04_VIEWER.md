# HDM-04 — Shared Hierarchical DataMatrix Viewer

**Scope:** Reusable, opt-in, read-only browser for one HDM-01 cell. This extends HDM-03 owner navigation; it does not replace the scalar `table-v1` workbench or create a physical child DataMatrix.

## API

`mountHierarchicalMatrixViewer(root, {open, children, table, raw, pageSize=40})` is exported from `static/hierarchical_matrix_viewer.mjs`. Each callback receives a JSON request containing an authorized source identity, exact `row_id`, `column_id`, and operation `mode`. Every child/table/raw request also includes the deterministic `node_id`, typed `segments`, `offset`, and `limit`. The owner must verify authority, source revision, and the structural path; the shared viewer cannot make owner decisions.

Use `viewer.inspect({source, row_id, column_id})` only after the user selects a cell. `viewer.destroy()` releases the local UI state. Instances are independent. No network or filesystem operation is initiated by PAH_Shared itself; the owner supplies callbacks.

The **Hierarchy** tab displays local node labels and supports nested navigation and breadcrumbs. **Table** presents a read-only *page* of the current node's children, using the owner-supplied tabular projection (not a materialized matrix). **Raw** shows original cell text at the root or explicitly labeled *normalized* JSON at descendant nodes (because arbitrary exact source substrings are not tracked by HDM-02).

The `open` response uses `ml-lab.structured-cell-inspection@1`, containing a validated HDM-01 reference. `children` uses the HDM-03 `pah-shared.hierarchical-children-page@1` schema. The first owner supplies `ml-lab.hierarchical-table-page@1` and `ml-lab.hierarchical-raw@1`; their content is validated as revision-bound, read-only text. Source content is always inserted using `textContent`, never interpreted as HTML. The viewer validates returned identity, source revisions, child positions, parent relationships, and page continuation before indexing nodes. It does not infer relationships from column headers.

In `matrix_workbench.mjs`, the optional `onInspect` callback adds an **Inspect structured cell** button for a selected original column and row. It does not change double-click editing, keyboard input, transformations, selection, or exports. Inspection refers to the authoritative *original* source rather than unsaved working edits; derived columns cannot be inspected through that original binding. When `onInspect` is absent, the previous workbench remains functional.

## Boundaries and next steps

- No extraction, subtree selection, persistent child matrix, implicit flattening, or scientific sample generation. HDM-05 onward supplies these deliberately.
- The read-only owner pages are paginated. No dataset-wide row/node cap is introduced, but the current ML_Lab owner re-parses the *entire selected cell* per request and can hit ordinary runtime/JSON parser memory/depth limits; scalable owner indexes belong in HDM-11.
- A nested JSON object is a containment tree; verified XML links will be handled separately under HDM-10.
- Live PAH host integration and full Flask request testing are not claimed by this artifact. The independent Chromium smoke uses locally intercepted callbacks.

## Offline validation

```bash
PYTHONPATH=src python -m pytest -q tests/test_hdm03_hierarchical_navigation.py tests/test_hdm01_hierarchical_contract.py tests/test_hdm00_scalar_gate.py
node --test tests/test_hdm04_hierarchical_viewer.mjs tests/test_hierarchy_adapter.mjs tests/test_matrix_editor.mjs tests/test_matrix_inspector.mjs
```
