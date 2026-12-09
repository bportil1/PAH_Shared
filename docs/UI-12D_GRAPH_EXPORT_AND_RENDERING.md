# UI-12D — Shared graph export and rendering foundations

**Scope:** PAH_Shared standalone source; builds on UI-12A and UI-12C. PAH's
existing UI-12B asset serving needs no new asset paths or dependencies. No
scientific consumer is migrated. No external services, dependency downloads or
remote repository operations are required.

## Delivered

- Viewport PNG using the existing styled SVG viewport export (same camera,
  visible coverage note and graphical frame). Explicit raster scale API and
  browser failure reporting; no silent rescaling or blank-file success. Release
  object URLs and canvas backing storage on completion/failure/cancellation.
- Complete **supplied-view** SVG with all supplied nodes and edges, independent
  of viewport/page/trace. Shared node/edge drawing geometry, complete layout,
  self-contained neutral colors, original coverage and source revision metadata.
  No claim that a partial upstream view is exhaustive. Visible labels follow the
  renderer's abbreviation policy; full labels are available in node titles.
  Overlay status is represented; scientific metric values remain in JSON.
- Batched, cancellable generation of the complete SVG, with progress counts.
  Validated snapshot frozen at export start; no partial file returned. This is
  progressive export generation, **not** progressive live whole-source rendering.
- Camera-only pan and zoom now preserve the live DOM frame, focusable elements,
  selection handlers and coverage. Page/selection/fit changes still redraw.
- Whole-source layer layout no longer spreads arbitrarily many group sizes as
  positional arguments to Math.max.

## Validation and acceptance

```bash
PYTHONPATH=src python -m pytest -q --ignore=tests/test_ui12c_graph_workbench_browser.py
node --test tests/*.mjs
PYTHONPATH=src python -m pytest -q tests/test_ui12c_graph_workbench_browser.py
```

Delivery validation: 75 Python tests passed; Node reports 54 tests passed,
including new structural export, snapshot isolation, cancellation, recorded
layout, camera DOM identity and mocked raster lifecycle checks. A synthetic
5,101-node/15,101-edge export includes every supplied record and reports all
20,202 records complete. New browser acceptance tests cover native PNG header
and dimensions, parsed SVG and cancellation/policy. Both new tests were blocked
at fixture setup by Chromium's `ERR_BLOCKED_BY_ADMINISTRATOR` on the local
loopback page. Do not weaken that policy; run in an authorized local browser.
Actual browser raster appearance, full SVG serialization and native downloads
remain unaccepted. Previous UI-12C browser gates also remain open.

## Completed-work ledger delta

UI-12D source delivered: viewport PNG, supplied-view SVG, cancellable export
batches, camera-only update path and large layer-layout argument-limit repair.
Patch delivery is not live acceptance or consumer migration.

## Pending roadmap delta

- UI-12: progressive interactive large-graph rendering (viewport-aware chunk
  generation, spatial indexing, stale-work cancellation, preserving selection,
  focus, accurate coverage and export semantics). The live renderer retains its
  honest frame/page budgets. Whole supplied-view SVG accumulates a complete DOM
  before serializing, so memory and final serialization remain platform-bound.
  Validation and layout also remain synchronous. Do not claim unlimited physical
  browser capacity or impose arbitrary source/operation-size rejection limits.
- Whole-supplied-graph raster export / tiling is separate from viewport PNG;
  browser raster dimensions can fail, and must not silently omit source records.
- Authorized browser acceptance of UI-12C/D; owner-specific inspectors and
  consumer-by-consumer parity/migration remain outstanding.
- UI-13–17, P1 and P2 retain existing sequencing.
- LT-01 (deferred): full ecosystem module/submodule synchronization for all
  objects that can and should be shared, with canonical ownership, regression
  and standalone operation preserved. Not activated by this patch.

These are roadmap/ledger deltas, not modifications to the absent canonical
Universal Roadmap or completed/pending ledgers.
