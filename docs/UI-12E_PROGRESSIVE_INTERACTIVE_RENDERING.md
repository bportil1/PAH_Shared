# UI-12E — Progressive interactive graph rendering

**Scope:** standalone PAH_Shared, after UI-12A/C/D. Existing PAH UI-12B asset
serving is sufficient; no new asset paths, dependencies, source graph schema,
owner-specific algorithms, or scientific consumers are introduced.

## Consumer opt-in

The default renderer remains `paged`, preserving existing overview and page
behavior. An owner can explicitly mount the progressive renderer:

```js
const workbench = mountInteractiveGraphWorkbench(container, view, {
  renderMode: 'viewport',       // opt in; default is 'paged'
  renderBatchSize: 100,          // objects per animation frame
  viewportOverscan: 80,          // extra viewBox units around camera bounds
  onSelect: event => inspectOwnerRecord(event),
  onViewportChange: frame => recordPresentationCoverage(frame)
});
```

Alternatively set `allowProgressiveRendering: true` to expose the workbench
mode toggle while leaving the default paged presentation intact. The bare
`mountInteractiveGraph` API accepts the same three rendering options and
provides `setRenderMode('paged' | 'viewport')`. `Overview` retains the existing
summary/group paging behavior; `Context` returns to the selected context
render mode. Selection from a group page in viewport mode returns to the
full-layout viewport. `refreshViewport()` rebinds scheduled batches after
moving the SVG between owner windows; the workbench calls it on detach/return.

## Delivered behavior and coverage contract

- A cached full-source layout and bounding-volume hierarchy over nodes and
  conservative edge geometry. Layout coordinates do not change with culling.
  Nodes and crossing edges can be candidates even if the edge's endpoint
  nodes are offscreen. Conservative hulls and overscan can include objects
  outside the exact visible pixels; this is not exact curve clipping.
- Pan/zoom reconcile candidates against mounted objects; retained objects
  keep DOM identity, handlers, selection styling and overlay status. Offscreen
  objects are removed from the DOM, never from the validated snapshot. Focus
  is retained for surviving elements, not for elements that have been culled.
- New SVG objects are inserted in configurable animation-frame batches. A
  generation guard and cancellation handle prevent obsolete work from adding
  elements after navigation, mode changes, model replacement or destruction.
  Selected records are prioritized; linked record selection recenters an
  offscreen bounding box, or explicitly recenters when requested. Directed
  trace filtering uses the existing trace contract, not new scientific logic.
- Frame coverage reports `scope: 'viewport'` (presentation scope only),
  `source_scope`, `source_seed`, source totals, supplied counts, actual
  rendered counts, target candidate counts, `rendering`, `overscan` and
  `trace_only`. The input schema and source coverage remain unchanged.
  `aria-busy` and status text distinguish pending and ready frames. Every
  batch emits `onViewportChange`; mode switches do not repeat selection events.
- Viewport SVG/PNG can capture an in-flight frame but explicitly label it as
  incomplete and retain actual counts and target coverage in SVG metadata.
  The complete supplied-view SVG and JSON operations remain independent of
  progressive presentation.
- Detaching and returning the workbench reschedules pending batches on the
  current owner window. No duplicate scientific instance is started.

## Boundaries

Batch size and overscan are presentation controls, not source-size limits.
Full fit can ultimately mount all supplied candidates, including very dense
frames. The spatial index, source validation, layout, per-camera queries and
removal reconciliation remain synchronous; batching only bounds the number
of new SVG objects created per callback. Repeated movement may supersede
pending additions. No backend streaming, worker-based index building,
level-of-detail aggregation, whole-graph raster tiling, or quantitative
performance guarantee is introduced. Source data must already be supplied by
its owner; no hidden requests, automatic sampling, or truncation are added.

## Validation and acceptance

```bash
PYTHONPATH=src python -m pytest -q --ignore=tests/test_ui12c_graph_workbench_browser.py
node --test tests/*.mjs
PYTHONPATH=src python -m pytest -q tests/test_ui12c_graph_workbench_browser.py -k progressive
```

Delivery validation: 75 Python tests and 61 Node-reported tests passed.
Seven new controlled-DOM regressions cover mounted vs target counts, source
provenance and overlay status, culling of offscreen nodes with crossing edges,
stale callback invalidation, selection and trace, mode switch, owner scheduler
rebinding, empty/invalid configuration, and partial export. The synthetic fit
case renders 5,101 nodes and 15,101 edges with 257-object batches (79
callbacks); zoom reduces mounted nodes without modifying supplied records.
This is a structural regression, not a real browser speed benchmark.

Two new native-browser tests are provided. Both were blocked at fixture setup
by Chromium `ERR_BLOCKED_BY_ADMINISTRATOR` on the loopback page; no bypass was
attempted. Browser progressive rendering, serialized partial export, and
native detach/return remain acceptance gates, along with UI-12C/D gates.

## Completed-work ledger delta

UI-12E delivered: opt-in progressive live viewport mode, stable layout and
spatial indexing, keyed visible DOM reconciliation, cancellable animation
batches, explicit frame coverage, and integration with workbench controls and
viewport exports. Source implementation delivered; native acceptance pending.

## Pending roadmap delta

- UI-12 remains open: owner-by-owner scientific viewer parity audit and
  adoption; other shared component families retain their audit/migration gates.
  Candidate next slice: UI-12F, consumer parity inventory and first approved
  integration, against actual current consumer snapshots; do not migrate a
  scientific graph merely because its basic rendering appears similar.
- Deferred shared graphical enhancements: whole supplied-graph raster export
  / tiling, performance profiling, and asynchronous index/reconciliation or
  additional level-of-detail mechanisms where measurements justify them.
- UI-13–17, P1 and P2 retain existing sequencing.
- LT-01 (long-term, deferred): full module/submodule synchronization of all
  underlying objects that can and should be shared; establish canonical
  ownership, preserve domain behavior and standalone independence, require
  parity/regression testing. Not activated by this patch.

These are deltas, not an overwrite of the absent canonical Universal Roadmap
or completed/pending ledgers. No external services, dependency downloads or
remote repository operations used.
