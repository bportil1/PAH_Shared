# SU-01 → SU-02 — Graph extraction handoff and acceptance matrix

**Planning only.** SU-01 has not moved source code. SU-02 should extract and
generalize the *existing* pyPIQUE graph-viewer implementation into PAH_Shared,
not implement a separate unrelated ML_Lab viewer or copy a full pyPIQUE UI
module. The neutral contract draft is in
`SU_01_INTERACTIVE_GRAPH_CONTRACT_DRAFT.md`.

## Proposed order of implementation

1. **Preserve the legacy APIs first.** Snapshot current PAH_Shared graph@1
   and hierarchy@1 Node tests. Do not rename their modules/functions or
   silently change limits/schemas. Add a new opt-in interactive view module and
   a narrowly-scoped CSS stylesheet in `src/pah_shared/static/` (names TBD).
2. **Extract pyPIQUE's working viewport/controller logic.** Start from
   `src/pique_py/static/model_explorer.js` `mount`, `fit`, `zoom`, `draw`, `layout`,
   `layerOverview`, `visibleGraph`, pointer/keyboard selection and camera
   interaction. Preserve the functioning behavior rather than re-writing from
   screenshots. Generalize the grouping/tier strategy through injected layout
   configuration instead of hardcoding PIQUE node types.
3. **Carry over concluded-view interactions.** Use
   `src/pique_py/static/concluded_graph.js` as a second behavioral reference:
   node/edge SVG selection, linked inspector and table row, selected state,
   keyboard activation, explicit directional/undirected edge styling and
   zoom/fit. Do **not** move its HTTP handlers, baseline/scenario editor,
   history/undo/redo or inferred quality-model provenance.
4. **Separate owner adapters from the neutral view.** pyPIQUE continues to
   produce its `graphFromPique`, `graphFromInformation`, `graphFromProbability`,
   and concluded-graph projections; a thin pyPIQUE view adapter maps display
   IDs, groups and recorded overlays to the shared API. ML_Lab later maps
   `StructuredObject` plus already-computed scientific reports, not raw XML
   or pyPIQUE objects, into this API.
5. **Test mixed graph families and view roles before migration.** Test tree,
   forest, DAG/multi-parent, cyclic network, directed plus undirected display
   edges, signed statistics, latent backing and topology-only samples with
   zero aligned observation rows. No invented tree ancestors or scientific
   estimates. Render-only view should be possible with missing science.
6. **Preserve local deployment.** PAH_Shared remains host-independent and
   offline, with packaged `.mjs`/`.css`, explicit version pins and no new
   network dependencies. The shared viewer should work in standalone modules
   as well as within PAH.
7. **Only after SU-02 passes:** SU-03 opts pyPIQUE into the shared component
   with old-view fallback. SU-04 opts ML_Lab into that exact shared component;
   preserve five tabs and nested Data/Feature Profiling/Representation/
   Comparison/General ML Tools panels. SU-05 onward adds branch statistics;
   SU-02 **does not** calculate branch variance or MI.

## Function responsibility handoff

| Existing pyPIQUE source | Reusable portion | Must stay in pyPIQUE |
|---|---|---|
| `model_explorer.js` `layout`, `layerOverview` | Deterministic grouping/layer layout, overview navigation, bounded pagination | PIQUE/HSQA fixed tier labels, inferred meaning, quality model node kinds |
| `model_explorer.js` `mount` / returned `update`,`fit`,`zoom`,`destroy`,`overview`,`context`,`focusSources` | SVG/view state machine, camera, selection, highlight in context, render budgets | PIQUE-specific trace definition, recorded-path interpretation, edge weight meaning |
| `model_explorer.js` `traceSources`,`traceInContext` | Generic graph traversal **only when producer supplies eligible edge roles/orientation** | Any assumption that sibling associations are ancestral dependencies; quality-model-specific filtering |
| `concluded_graph.js` `drawGraph`, `select`, `populateTables` | Node/edge visual objects, keyboard selection and synchronized table inspector | `loaded`/`graphComparison` validation, diagnostic editors, scenario state and history, evaluation requests |
| `concluded_graph.css`, `visualizer.css` | Scoped SVG classes, overlays, focus rings, viewport/inspector style tokens | Whole-page layouts, PIQUE palette semantics as authoritative data labels |
| `concluded_graph.py`, `shared_concluded_graph_pilot.py` | Producer-specific adapter can *use* new neutral view schema | Full package verification, source fingerprints, main/backing separation, signed MI interpretation |

## Compatibility and regression gate matrix

| ID | Input / check | Gate |
|---|---|---|
| G-01 | PAH_Shared graph@1 documented and existing Node tests | No breaking change in coordinates, self-loop/direction handling, label safety, limits, or return shape |
| G-02 | PAH_Shared hierarchy@1 tests | No breaking change in ordering, cycle/depth rejection, nonmutating DOM |
| G-03 | pyPIQUE Standard model explorer (real or representative) | Existing selection, directional trace, local pan/zoom/fit, overview, layer/drill-down and node/edge inspection preserved |
| G-04 | pyPIQUE MI network and probabilistic backing | Recorded signed associations, MI/PMI units, explicit PF reporting and learned-backing separation not altered |
| G-05 | pyPIQUE concluded model IG-1–IG-5 | Verified load/edit/evaluation/history remain owner-controlled; no false recomputed latent/posterior values; stale overlays invalidated |
| G-06 | ML_Lab tree/forest/DAG/cyclic `StructuredObject` | Display never changes source topology; mixed display direction not forcibly coerced; tree-only operations gated by owner |
| G-07 | ML_Lab XML hierarchy view | Existing field-selector, null provenance, namespace, extraction-preview, nested active tab links intact |
| G-08 | Graph/table selections | Stable original IDs; keyboard focus, accessible metadata, no injection; view/source revisions in event payload; selection stale state cleared |
| G-09 | Source/branch overlay | Numeric value, unit, estimator, support and unavailable status preserved. Null is not zero; percentages require a specified denominator |
| G-10 | Large graph and viewport | Sampled/filtered/overview coverage labeled, no silent data loss, bounded DOM rendering, predictable fit/zoom and view changes |
| G-11 | Offline packaging and modules | No CDN, no automatic fetch, no persistent writes, no cross-module private DB reads, no required PAH process |
| G-12 | Hosted browser smoke | Real browser interaction and two project workspaces; verify local assets and no stale visual or computed results after switching sources |

## Test source pointers (existing baseline)

- PAH_Shared: `tests/test_graph_adapter.mjs`, `tests/test_hierarchy_adapter.mjs`.
- pyPIQUE: `tests/test_model_explorer_graph.py`, `tests/test_mx19_selection_context_root_trace.py`, `tests/test_mx20_information_trace_diagnostics_default_edges.py`, `tests/test_ig5_browser_contract_node.cjs`, `tests/test_p5_17_shared_concluded_graph.py`.
- ML_Lab: `tests/test_ml_uw_28_structured_object.py`, `tests/test_ml_uw_37_cross_module_adapters.py`, `tests/test_ml_uw_36_structured_workbench.py`, and the existing XML UI/structure tests.
- Actual integrated browsers and genuine concluded model/source exports remain **unverified** and must be tested in SU-03/SU-04/SU-11 as applicable. Passing static tests cannot substitute for those gates.

## SU-02 deliverable boundaries

**Implementable:** one new packaged shared interactive viewer, generic graph
view validation/projection, neutral layout/selection/inspection events and
scoped CSS, with tests for tree/DAG/cycles, mixed direction, accessibility and
display/overlay provenance.

**Not implementable in SU-02 by default:** a new pyPIQUE scorer, MI/CMI
estimator, Bayesian network fitter, XML extraction parser, path-to-observation
binder, automatic variance-driven pruning engine, PAH-host singleton or shared
SQLite. Those belong to their respective owners or later SU sprints.

**Acceptance:** original PAH_Shared v1 APIs and focused consumer tests remain
intact; extracted implementation is demonstrably derived from and functionally
compatible with the pyPIQUE viewer. All consumers opt in separately with
reversible fallbacks, and SU-02 introduces no top-level navigation changes.
