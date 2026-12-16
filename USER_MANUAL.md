# PAH_Shared — User and Consumer Manual

**PREPARED & AUTHORED BY BRYAN PORTILLO**  
**Audience:** Research software integrators, application developers, and scientific users  
**Edition:** December 2026 · Source-aligned to PAH_Shared 0.4.2

## 1. Purpose and responsibilities

PAH_Shared supplies common visual components for independent scientific applications. It is a presentation-and-contract package, not a host service. Use it when a dataset, matrix, chart, network, or hierarchy should be displayed consistently without copying a separate UI implementation into every application.

**Consumer-owned decisions:** The owning application selects scientific data and its units, constructs snapshots, controls access, persists changes, performs calculations, and handles full-data queries. PAH_Shared validates/presents what it receives; it does not authorize an operation merely because a control is visible.

## 2. Table snapshots and read-only rendering

The Python entry points are `pah_shared.validate_snapshot(snapshot)` and `pah_shared.select_view(snapshot, scope=...)`. The corresponding browser functions are `validateSnapshot`, `selectView`, and `renderReadOnlyTable` in `table_view.mjs`. `table_component.mjs` supplies `mountTable` and `autoMountTables` for the richer browser grid.

A table snapshot includes:

| Field | Meaning |
| --- | --- |
| `schema_version` | Version of the shared view-model contract (`1.0`) |
| `data_scope` | `complete` for full data or `server_page` for an explicitly paged window |
| `source` | Owner, artifact identity, and revision |
| `columns` | Stable column IDs, display titles, and value types |
| `rows` | Stable row IDs and column-keyed values |
| `view` | Presentation preferences, page index/size, and supported filters/sorts |

The renderer may sort, filter, and paginate a **complete** snapshot. A `server_page` contains only a known window. An operation requesting *all matching rows* from such a window is rejected rather than silently treating the visible page as the entire dataset.

**Scientific caution:** View filters and display formatting do not alter the recorded data or establish statistical validity. A summary shown from a partial window must not be presented as an all-data statistic.

## 3. Table exports and interaction

`table_exports.mjs` supplies `exportCsv`, `exportTex`, and `exportSvg`. The interactive table component exposes CSV/TeX/SVG/PNG output using the selected validated view. For complete snapshots, the default export scope is the filtered/sorted matching dataset rather than merely the current page. For server windows, the owning application must provide an authorized complete snapshot or query if a full export is requested.

Browser consumers can mount a table directly with `mountTable(container, snapshot, options)`, or place the snapshot on a `data-pah-shared-table` element and call `autoMountTables()`. Cell activation is a callback supplied by the consumer; it is not a PAH_Shared write operation.

## 4. Editable scientific matrices

`matrix_editor.mjs` provides `mountMatrixEditor(root, {loadPage, saveDraft, onSaved, validateCell})`. The consumer supplies the backing page and decides whether a draft can be saved. The component supports editing, keyboard and selection behavior, clipboard operations, undo/redo, and controlled draft saving. Stable source coordinates are used rather than silently mapping draft edits through a table's user-facing sort order.

Use `parseMatrixTSV` and `formatMatrixTSV` for tab-separated clipboard data. The component is not a database and does not automatically resolve simultaneous edits in two independent application processes.

## 5. Plots, graphs, and hierarchy

| Asset | Public functions | Purpose |
| --- | --- | --- |
| `plot_adapter.mjs` | `validatePlotModel`, `plotViewport`, `renderPlotSVG` | Model validation and SVG plot rendering |
| `graph_adapter.mjs` | `validateGraphModel`, `graphViewport`, `renderGraphSVG` | Neutral graph-model validation and SVG output |
| `hierarchy_adapter.mjs` | `validateHierarchyModel`, `hierarchyRows`, `renderHierarchyDOM` | Hierarchical data display |
| `interactive_graph_view.mjs` | `validateInteractiveGraphView`, `mountInteractiveGraph`, `interactiveGraphTrace`, `interactiveLayerOverview` | Local interactive graph inspection and navigation |

The interactive graph view adds a higher-level browser workbench around a validated graph. It remains neutral to the graph's original meaning: MI values, AST dependencies, and XML path relationships are not interchangeable measures. The owning module must supply the correct labels, edges, meanings, and units.

The `static_asset(name)` Python helper exposes the explicitly allowlisted packaged presentation assets, including `interactive_graph_view.mjs` and `interactive_graph_view.css`. Serve the two interactive graph assets together; unknown names and paths are rejected. The package does not register a web route automatically.

### 5.1 Optional interactive graph workbench (UI-12C)

Existing `mountInteractiveGraph` consumers remain unchanged. New consumers can
opt in to the shared toolbar using the same two assets and the same graph model:

```js
import { mountInteractiveGraphWorkbench } from './interactive_graph_view.mjs';
const workbench = mountInteractiveGraphWorkbench(root, view, {
  onSelect: selection => inspectOwnerRecord(selection),
  onViewportChange: frame => showOwnerCoverage(frame),
  onError: error => showOwnerError(error),
  allowExport: true,
  allowDetach: true,
});
// The underlying viewer retains its existing API.
workbench.viewer.update(nextView, {preserveSelection: true});
// On owner unmount, dispose the entire workbench, including any popup.
workbench.destroy();
```

The workbench provides zoom, fit, overview, context, directed trace, previous/next
page, fullscreen and new-window controls. The new window moves the same live
workbench, not a second application instance; returning or closing it restores
its camera, current page and selected ID to the original container. Owner
inspectors remain in the original application unless separately integrated.
It requires a browser permitting local popups and the graph CSS served at the
same-origin sibling URL of the module. Fullscreen requires browser support and
permission. Failures are reported rather than silently approximated. Keep the
original mount container alive until `workbench.destroy()`.

**Export scope:** `Export viewport SVG` captures the current camera and rendered
frame, including resolved graph styling and explicit coverage/revision metadata.
The camera can clip the frame. `Export supplied graph JSON` returns all supplied
validated presentation records and overlays, irrespective of the current page.
It does not fetch missing records or export the original scientific artifact.
`viewer.snapshot()` provides a detached copy for owner-controlled operations;
`exportInteractiveGraphSVG(viewer)` returns SVG text. Both toolbar export actions
are local downloads following explicit user input. `allowExport` and `allowDetach`
control exposure, not access authorization: the owner is responsible for the data
it supplies to the browser and for applicable access/export policies.

**Additional graphical exports (UI-12D):** `Export viewport PNG` rasterizes the
same styled viewport SVG and visible coverage note at its normal pixel dimensions.
`exportInteractiveGraphPNG(viewer, {scale, signal})` returns a PNG Blob; scale
changes the requested output dimensions, never the graph coverage. Browser
allocation, decoding or encoding failures are reported, not silently downscaled.
PNG does not retain the SVG description metadata; use SVG or JSON for provenance.
`Export supplied graph SVG` renders every supplied node and edge in the complete
supplied layout, independent of the current page/camera/selection. This uses a
neutral, self-contained vector style; visible labels are abbreviated as in the
viewer, full labels remain in node titles, and metric values remain in JSON.
The SVG description and footer distinguish supplied counts from owner-source
counts and preserve the original coverage scope and revision. A sampled/filtered
source cannot become exhaustive through export. Whole-supplied SVG is not a
pixel-sized PNG and does not fetch unseen records. Zoom in on large vector files.

For owner-controlled use, `await exportSuppliedGraphSVG(input, {document,
width, height, batchSize, signal, onProgress})` returns SVG text. Progress counts
completed supplied nodes and edges; `batchSize` controls work between event-loop
yields, not graph acceptance. The export freezes its validated input at start,
can be cancelled, and never returns a partial file on cancellation. Toolbar
exports are explicitly triggered; ongoing exports disable other export buttons
and can be cancelled or are aborted on workbench destruction/window return.

Large sources still use explicitly labelled live frame budgets and page navigation;
there is no total node/edge count cap or per-overlay metric-count cap. Pan and zoom
now update the camera transform rather than rebuild the live frame. The complete
SVG export builds its DOM in batches; input validation, layout, final XML
serialization and raster encoding still have synchronous/browser-dependent work.
This is not yet progressive/chunked all-source interactive rendering. Whole-graph
PNG/tiling and owner-specific detached inspectors require further parity work.

## 6. Integrating with existing applications

1. Install PAH_Shared in the **consumer application's own environment**.
2. Build a snapshot or neutral view model using the owning application's data adapter.
3. Serve the `.mjs` and `.css` assets from the local application's static route or copy them into its packaged assets.
4. Mount the selected component in a compatible browser document. Supply consumer callbacks only for operations the module supports.
5. Verify input validation, export scope, the absence of silent truncation, and scientific meaning in the actual consuming application.

There is no requirement to launch PAH Core or an independent PAH_Shared server. The package itself makes no external service requests or CDN dependencies. Local consumers may nevertheless have their own network behavior.

## 7. Troubleshooting

| Symptom | Check |
| --- | --- |
| Python cannot import `pah_shared` | Confirm the package is installed in the active environment |
| Browser cannot load a module | Confirm the consumer serves the specific `.mjs` path and correct MIME type |
| All-matching export is refused | Check whether the snapshot is a `server_page` rather than complete data |
| Data changes do not persist | Confirm the owning module implements and authorizes `saveDraft` |
| Interactive graph is unavailable | Confirm `interactive_graph_view.mjs` and its CSS are served together |
| A consumer renders differently after an update | Check the installed PAH_Shared version and the consumer's contract/adapters |

For installation, offline packaging, and local consumer update commands, see [INSTALL.md](INSTALL.md). For the short overview, see [README.md](README.md).

## 8. Attribution

Documentation prepared and authored by **Bryan Portillo**. The package's shared graph interface has a documented relationship to earlier pyPIQUE graph code; technical presentation components should not be treated as ownership claims over underlying scientific frameworks or third-party work.

*PAH_Shared documentation | User and Consumer Manual*

## INT-01-03D.1 — External communication runtime contract

PAH Core owns the host policy; PAH_Shared 0.4.1 exposes the read-only
`pah_shared.runtime_policy` API (contract version 1). No PAH installation or
network client dependency is required to import it. For an actual external
operation, consumers must call the gate **before every request or transfer**:

```python
from pah_shared.runtime_policy import ExternalPolicyError, require_external

# Inside the owner service, immediately before the actual external request:
require_external("research_service", standalone_allow_external=False)
# The owning service performs its existing request here, only if permitted.
```

For a standalone application, `standalone_allow_external` can be an explicit
boolean supplied by the owner's existing permission/consent workflow (default
False). It has no effect on managed permission. Do not add a second PAH policy
store or pass a hard-coded True to bypass owner consent. A partial managed
binding (including a host or module instance marker) cannot fall back to
standalone behavior. Local file access, scientific computation, and verified
loopback communication do not require an external permission check; unknown
or unverified destinations must not be treated as local. Redirects, retries,
subprocess transfers and other secondary network paths need their own checks.

The supported operation/transport pairs are `git_acquisition`, `git_refresh`,
`workspace_git` (each with explicit `ssh` or `https`), and
`dependency_download`, `browser_asset_download`, `system_tool_download`,
`research_service`, `application_service` (each with no transport argument).
The operation names follow PAH Core's INT-01-03D policy catalog. Unknown pairs
fail closed. Existing owner checks and transport/destination restrictions
still apply.

`runtime_policy_snapshot()` reports scope, validation, host permission, launch
permission, current and launch revisions, revision changes, inherited offline
restrictions and blockers. `external_decision()` returns a decision without
performing an operation. `require_external()` raises `ExternalPolicyError`
(a `PermissionError`) with a safe `decision` dictionary on denial. Neither
method writes policy metadata or contacts a service. Do not cache approvals,
and do not log raw policy bindings, request URLs or credentials in diagnostics.

Managed processes receive `PAH_EXTERNAL_POLICY_FILE`,
`PAH_EXTERNAL_POLICY_REVISION`, and `PAH_EXTERNAL_POLICY_ALLOW` from PAH Core.
Each decision reopens the canonical file and validates its exact schema and
revision. Missing, unreadable, malformed or partially bound policies deny.
A live denial takes effect at the next guarded operation, including when a
previously permitted runtime remains running. A runtime launched with denial
cannot be promoted by a file change: restart is needed to reconsider launch
restrictions. `PAH_LOCAL_ONLY`, `PIP_NO_INDEX`, and `GIT_ALLOW_PROTOCOL` retain
their restrictive semantics. PAH's isolated recipes remain offline even when
host permission is enabled. A changed revision alone does not grant permission.

This is cooperative application-level enforcement, not a firewall, revocation
of in-flight I/O, or a guarantee that unmodified owners obey it. Each owner
must integrate the gate at the actual external I/O boundary and test denial,
permission and revocation. Do not expose environment mutation or standalone
permission flags as a way to override managed policy.
