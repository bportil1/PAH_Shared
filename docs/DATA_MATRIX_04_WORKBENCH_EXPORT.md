# DATA-MATRIX-04 — Owner-backed working matrix and final extraction

This is an opt-in extension of the existing matrix editor, not a replacement for legacy paged draft editing or read-only analytical matrices. No module-specific routes or storage are added. The owner must explicitly grant `select`, `export`, and `transform` on a complete snapshot and resolve/verify its current source revision for **every** callback; never accept a client-supplied snapshot as authoritative. The working snapshot is transient and cannot be directly extracted using the legacy table contract.

## Python adapter

`matrix_workbench_preview(snapshot, request)` accepts exactly `source`, `operations`, `page` (zero based), `page_size` (positive). It replays the ordered recipe on the complete source, computes exact full-cohort column profiles and diagnostics, and returns a display page of raw visible columns/rows, the original source, the distinct working source and the canonical operations. Page size is only a display choice. It does not truncate the profile or export. The current implementation is in-memory and synchronous.

`matrix_workbench_export(snapshot, request)` accepts exactly `source`, `working_source`, `operations`, `column_ids`, `row_ids`, `format`. Replays the original recipe and verifies the preview identity, permissions and selected stable IDs. `row_ids: null` means all source rows in original row order; an explicit ordered list is supported by the backend. Duplicate output titles are rejected (rename explicitly). `format` is `csv` or `tsv`. No source mutation or filesystem I/O occurs.

Returns `pah-shared.matrix-delimited-export@1` with `text` (UTF-8, CRLF, properly quoted raw values) and `manifest` (format, SHA-256 over exact UTF-8 text, ordered column metadata, ordered row IDs, absent/null cell coordinate lists with zero-based indexes, original source-bound transformation plan and diagnostics). Empty strings are preserved as values; CSV/TSV alone cannot distinguish them from absent and null, so retain the accompanying JSON. Raw formula-like strings are not rewritten: import as text in spreadsheet software rather than executing formulas. No implicit numeric rounding or use of display-only formatting. No automatic output overwrite; the consuming module owns any derived-file persistence, registration and atomic write policy.

## Browser adapter

```js
import {mountMatrixEditor} from './matrix_editor.mjs';
import {mountMatrixWorkbench} from './matrix_workbench.mjs';
const editor = mountMatrixEditor(root, {
  workingMatrix: {mount: mountMatrixWorkbench, options: {
    source: verifiedSourceIdentity,
    preview: request => ownerPreview(request),
    finalize: request => ownerFinalize(request),
    pageSize: 50,
  }},
});
```

The callbacks can be async. The optional mode replaces the legacy cell-draft UI only for that explicitly opted-in instance. `editor.ready` resolves after initial preview; `destroy()` unmounts. Use the inspector to group, sort, select and explicitly apply the proposed column layout. Search/filter/inspection sort alone do not change the working grid. Applied layout is retained across recipe changes; newly derived columns are appended to the selected layout. Pending unapplied inspector changes are not included in final extraction. The grid shows raw data on a page; edits use explicit row/column IDs, not display coordinates. Manual duration creation uses start/end, timestamp or clock mode, units, explicit negative policy, and new title. Rename, declare type, single-cell edit (including explicit null), undo last operation and reset are available. Operations are replayed by the Python owner, and a rejected operation retains the last valid preview. Use the explicit finalization button, then download both data and provenance. Changing recipe/layout invalidates the prior downloadable result. Browser export includes all rows; explicit row-subset ordering is currently a backend-only operation. This mode does not reproduce legacy rectangle paste, keyboard navigation or redo yet; consumers may retain the old editor until integration parity is established.

## Acceptance

Backend tests verify exact CSV/TSV order, raw quoting, row IDs, missingness sidecar, source preservation, full-cohort profiles, stale and hidden ID rejection and permissions. Browser tests use real local Python preview/finalize callbacks in installed Chromium, without network or a listening server. ML_Lab and other consumer integration remain separate patches; the module must grant the capability, connect callbacks and ensure output persistence is explicit.
