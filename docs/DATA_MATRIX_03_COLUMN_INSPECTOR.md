# DATA-MATRIX-03 — Shared column inspector and layout selection

## Contract

`matrix_column_profile(snapshot)` returns `pah-shared.matrix-column-profile@1`
with source identity/revision, exact complete-row coverage, select/export
capabilities and per-visible-column statistics from DATA-MATRIX-01. It refuses
server-window inputs and does not transmit raw rows, hidden columns or cell
values. Statistical types are declarations, not inferred from cardinality.
Undeclared types group by storage kind. Constant means one observed non-null
state; near-constant means multiple states with dominant proportion >= 95%.
Absent and explicit null counts remain separate. All-missing is not constant.
Owners must regenerate the profile after source/working revision changes.

## UI integration

Serve `matrix_inspector.mjs` and `matrix.css` using the existing public
`static_asset` accessor. The inspector can mount independently or alongside the
existing matrix editor. For example, with an owner-provided complete profile:

```js
import {mountMatrixEditor} from './matrix_editor.mjs';
import {mountMatrixColumnInspector} from './matrix_inspector.mjs';
const editor = mountMatrixEditor(root, {
  loadPage, saveDraft, onSaved,
  columnInspector: {
    mount: mountMatrixColumnInspector,
    profile: ownerColumnProfile,
    onApply: layout => { proposedLayout = layout; },
  },
});
```

The optional injected mount function avoids forcing existing consumers to serve
new assets. `onApply` is a synchronous proposal callback, not an export action.
`getLayout()` returns `{source, column_ids}`; the editor exposes the inspector
handle as `editor.columnInspector`. An independent mount accepts the same
profile and callback. The owner is responsible for ensuring the profile belongs
to the displayed dataset and checking its revision and permissions again on
receipt. Browser state is not an authority for export or access control.

Search, filter and inspection sorting do not change selection/order. Select or
deselect filtered columns explicitly. Grouping changes proposed order, with
first-occurrence group ordering and stable within-group order as in the Python
backend. The explicit “Use inspection sort as order” operation uses all columns,
not just the search/filter matches. Reset restores original order and all visible
columns. A dedicated preview lists selected column IDs in proposed order (titles
shown, IDs available on hover); empty layouts cannot be submitted. The inspector
permits read-only profiling while disabling selection when the owner disallows it.
No automatic exclusion or coercion occurs. Owner-provided text is rendered as
text, not HTML. Multiple instances hold independent selection state.

## Boundaries and next increment

This patch does not modify the legacy paged grid ordering or its `saveDraft`
payload. Pending cell edits are not included in a source-only profile. An owner
can provide a transformed working snapshot profile from DATA-MATRIX-02, but the
working revision remains distinct and non-exportable. The owner must retain the
original transformation recipe and validate the working revision before
finalizing `matrix_transformation_plan`; never export a draft as an original
snapshot. DATA-MATRIX-04 will integrate working values, stable identities,
explicit layout commitment, duration controls and finalized export. DATA-MATRIX-05
will connect ML_Lab's owner-backed ingestion and profile refresh. Existing
consumers need not change until they opt in. No new dependencies or hard operation
size limits are introduced; complete profiles currently use in-memory snapshots
and all profile rows are rendered. No module-specific scientific logic is added.

## Validation

Run `PYTHONPATH=src python -m pytest -q tests/test_matrix_inspector.py
 tests/test_matrix_inspector_browser.py tests/test_matrix_working.py
 tests/test_matrix_transform.py` and `node --test tests/test_matrix_inspector.mjs`.
Browser tests use local inline modules and abort network requests, avoiding any
server or external assets. Chromium and Playwright must already be installed.
