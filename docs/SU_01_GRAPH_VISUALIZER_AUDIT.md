# SU-01 — Existing graph visualizer audit (architecture-only)

Status: **audited; proposed extraction contract; no runtime code moved**.
Source inputs (local uploaded archives, 2026-11-24): `pyPIQUE-main(6).zip`,
`ML_Lab-main(7).zip`, and `PAH_Shared-main.zip`. This document belongs to
PAH_Shared because the next sprint, SU-02, would implement the neutral rendering
and interaction infrastructure here. It is **not** an approval to migrate code,
change consumer dependencies, or replace either module's UI.

## Outcome

We have the three sources required for SU-01. **There is not yet a shared
interactive graph engine.** PAH_Shared's existing `pah-shared.graph@1` and
`pah-shared.hierarchy@1` are deliberately bounded, read-only display adapters.
pyPIQUE, independently, has a substantial interactive model explorer and a
standalone concluded-model graph viewer. ML_Lab has a validated, domain-neutral
scientific structured-object API and an XML-specific interactive tree inspector,
but no reusable interactive graph/statistical branch explorer.

The correct engineering direction is **reuse of actual pyPIQUE renderer and
navigation implementation** in PAH_Shared (not visual imitation or an unrelated
ML_Lab SVG viewer), while separating all domain-specific model logic. The
shared library provides presentation and interaction primitives; each consumer
continues to own validated graph projections, statistics, model state, data
access, authorization, persistence, and scientific interpretation.

## 1. Source inventory and extraction classifications

All paths are relative to their respective repository roots.

| Owner | Existing file / API | Existing behavior | SU-02 disposition |
|---|---|---|---|
| PAH_Shared | `src/pah_shared/static/graph_adapter.mjs`: `validateGraphModel`, `graphViewport`, `renderGraphSVG` | Validates `pah-shared.graph@1`, draws safe coordinate-based SVG, direction-specific arrowheads, self-loops | **Preserve** v1 and existing tests. Build new opt-in interaction layer alongside it; reuse its safe SVG primitives/validation approach where possible |
| PAH_Shared | `src/pah_shared/static/hierarchy_adapter.mjs`: `validateHierarchyModel`, `hierarchyRows`, `renderHierarchyDOM` | Static trees/forests, ordered nodes, depth/cycle validation | **Preserve** v1; offer a new tree/graph projection bridge without pretending all networks are trees |
| pyPIQUE | `src/pique_py/static/model_explorer.js`: `mount`, `layout`, `layerOverview`, `traceSources`, `traceInContext` | **Primary reusable interactive engine**: SVG drawing, pointer pan, wheel/keyboard navigation, zoom/fit, selection, in-context trace, explicit layer summaries, paged dense-layer drill-down, edge-label toggles | **Extract/generalize** rendering, view state, controls and opt-in tracing with source tests. Replace hardcoded PIQUE tier semantics with consumer-supplied display grouping/edge roles |
| pyPIQUE | `src/pique_py/static/model_explorer.js`: `graphFromPique`, `addRecordedDiagnostics` (internal), `graphFromInformation`, `graphFromProbability`, `withLinearTqi`, `nodeValueForView`, `edgeMetricName` | Builds domain-specific quality/probability/information graphs and presentation values; includes HSQA/PIQUE attribution rules | **Keep in pyPIQUE**; provide a thin adapter into neutral display-view objects; don't move scoring or infer learned links |
| pyPIQUE | `src/pique_py/static/concluded_graph.js`: SVG creation, `drawGraph`, `select`, `populateTables`, `applyViewBox` | Standalone layered concluded-model viewer, zoom/fit, edge/node inspector and graph/table linked selection | **Extract transferable interaction behavior**, not the entire controller; use as the parity baseline for the standalone graph UI |
| pyPIQUE | `src/pique_py/static/concluded_graph.js`: `evaluateScenario`, `updateDiagnosticEditor`, `graphComparison`, `journal`, `/api/concluded-graph/*` requests | Verified hypothetical quality-model evaluation and identity-bound unsaved scenario history | **Keep in pyPIQUE**. Only project *recorded* visual overlays to the common viewer; never move evaluation or editing policy into shared code |
| pyPIQUE | `src/pique_py/static/concluded_graph.css`, `visualizer.css` (`.mx-explorer-*`) | Two established graph styles, selection/highlighting, toolbars/inspector, viewport | Extract **opt-in, namespaced** shared classes/tokens; maintain pyPIQUE's existing selectors during migration |
| pyPIQUE | `src/pique_py/concluded_graph.py`, `shared_concluded_graph_pilot.py` | Native/MI concluded graph roles, verification, separate learned backing; optional projection to graph@1 | **Keep producer ownership** and immutable manifest verification. v1 display pilot stays additive; new rich view must not reconstruct missing science from graph@1 |
| pyPIQUE | `src/pique_py/static/visualizer.js` and `templates/visualizer.html` | Main application controller; mounts `window.PiqueNetworkExplorer`; handles findings, model selection, metrics, SAT, exports, UI | **Keep in pyPIQUE**. SU-03 can change only the narrow mounting adapter; no wholesale transfer of this ~6,000-line module |
| ML_Lab | `src/ml_lab/structured/object.py` and `structured/{descriptive,information,probabilistic,transformations,comparison}.py` | Validated structural topology, observation cells, information/variance methods, candidate transformations and comparison | **Keep in ML_Lab**. Provide display-only projection from `StructuredObject`; don't move calculations to PAH_Shared |
| ML_Lab | `src/ml_lab/structured/adapters/cross_module.py` | Imports pyPIQUE main/backing and PAH_Shared graph@1 as **scientific structured objects**, flags mixed-direction projection and metadata loss | **Keep**; distinguish *scientific import* from the new **presentation adapter**. graph@1 cannot recover missing scientific provenance |
| ML_Lab | `src/ml_lab/ui/static/ml_lab_xml_structure.js` | Interactive XML hierarchy with expansion/collapse, keyboard selection, namespace/cardinality inspector and extraction preview | **Keep XML extraction semantics**, gradually move neutral tree navigation/selection to shared components after UI parity; don't break XML subpanels |
| ML_Lab | `src/ml_lab/ui/templates/ml_lab_ui/workbench_structured.html`, `ui/structured_workbench.py` | Five-section structured workflow with explicit actions and JSON reports, but no linked branch-level graph/statistical viewer | **SU-04 consumer integration** via existing five tabs, without changing navigation, dataset selection or triggering computation on load |

### Existing limits and notable implementation differences

- `pah-shared.graph@1`: maximum **2,000 nodes**, **10,000 edges**, bounded IDs/labels, required owner-supplied finite x/y; **no layout, selection, inspector, scientific metadata, or interactive zoom**. Supports explicit per-edge direction, including self-loops. Source: `docs/GRAPH_ADAPTER_CONTRACT_V1.md`.
- `pah-shared.hierarchy@1`: maximum **5,000 nodes**, depth **64**, explicitly validated parents/forests, static semantic DOM; **no expansion or interaction**. Source: `docs/HIERARCHY_ADAPTER_CONTRACT_V1.md`.
- pyPIQUE `model_explorer.js` uses a *visual tier layout*; its tiers (TQI, quality aspect, PF, latent, measure, diagnostic), ancestry rules, and edge metric meaning are **PIQUE-specific**. The same implementation supports pan, focus, zoom, selection, and overview. It currently pages dense tiers in groups of 12 with up to 72 neighboring nodes and can limit drawn dense edges; rendering coverage must not be confused with total scientific topology.
- pyPIQUE concluded viewer groups by supplied `node.layer` and has a separate `learned_probabilistic_backing`. A graph with mixed directed and undirected recorded edges must preserve both visual semantics; unrecorded ancestry must never be invented.
- ML_Lab `StructuredObject` explicitly separates graph structure and aligned observation cells. `shared_graph` is **only a display-data import**; graph topology alone is not a statistical sample. The new viewer must never treat node values, MI edge weights or coordinates as empirical observations.
- `PAH_Shared-main/pyproject.toml` currently declares **0.4.0**; its README still opens with older P5-02/v0.1.0 historical language. Treat the package metadata as authoritative when planning release pins; don't silently assume an existing newer interactive API.

## 2. Ownership matrix

| Concern | New neutral PAH_Shared code | pyPIQUE | ML_Lab |
|---|---|---|---|
| SVG/DOM primitives, zoom, pan, fit, deterministic display layout | **Own** | Consume | Consume |
| Node/edge selection, keyboard focus, linked table selection, inspector event plumbing | **Own** | Own inspector *content* | Own inspector *content* |
| View/overlay styles, graph-layer visibility, bounded overview/pagination, exact coverage labels | **Own** | Select display modes | Select display modes |
| Graph-projection validation, display node/edge IDs and interaction callbacks | **Own neutral contract** | Convert model exports | Convert `StructuredObject` and analysis results |
| Source XML/AST parser, quality model validation, MI/CMI estimators, CPT fitting, pruning optimization | **Never** | pyPIQUE-owned methodology/quality semantics | ML_Lab-owned general science |
| Auth, source file verification, per-project SQLite, job state, server endpoints, scenario evaluation/history | **Never** | Own where applicable | Own where applicable |
| Branch-to-observation mapping, support/error bars, statistical simplification candidates | **Display only** | No HSQA data inferred | **Own, from SU-05 onward** |

The same *underlying viewer* must run with both consumers' adapters; one viewer implementation plus consumer-specific adapters, **not** copied-and-diverged code.

## 3. Scientific and behavioral invariants

1. Source structure, empirically estimated statistical-dependency graph, and explicit probabilistic-model graph are **separate views**. Switching view never reclassifies edges or changes the source.
2. Edge `directed` and `relationship` are recorded presentation facts; no assumed tree, causal interpretation, model conditional, or learned connection. Tree-only actions are capability-gated by ML_Lab, not the renderer.
3. Every displayed metric identifies quantity, unit, estimator, source revision, observation support, and unavailable/insufficient-support status when relevant. Do not render a `null` as zero or a percentage unless the scientific producer defines its denominator.
4. Graph layouts, node sizes and highlight colors are **presentation**, not measured variance, probability, or network strength unless explicitly mapped from a validated numerical report and labeled.
5. Graph/table selection must reference **original stable node/edge IDs** and the source revision. No labels or tree paths used as substitute IDs; no implicit import/casting of one topology into another.
6. Incomplete display subsets (summarized layers, paged nodes, thresholded edges, collapsed subtrees) must report *rendered vs original* counts and selection scope. The full source graph and observation data remain unmodified.
7. Source modules control file permissions, fingerprint checks, scenario state, export, database writes and authorization. PAH_Shared makes **no** external requests and never writes source objects.
8. Concluded-model history, editable diagnostic baselines, scenario propagation, and learned-backing immutability remain pyPIQUE's responsibility. A UI overlay is not scientific recomputation.
9. ML_Lab continues to own the five top-level workbench tabs and active contextual subpanels. Selecting a graph branch never silently launches training, estimators, or data transformation.
10. Local/offline assets only. Escape all source labels and inspector content, maintain keyboard and screen reader controls, and preserve consumers' fallback viewers until verified parity.

## 4. Source baselines for repeatable review

These are **individual file digests**, not Git revision IDs or repository attestation. Extracted ZIPs contain no `.git` metadata.

| Repository/file | SHA-256 |
|---|---|
| pyPIQUE `static/model_explorer.js` | `7e79d63513cd4ddc16e66aec45d3476b784175ca2cc90e71074d02247f87c25f` |
| pyPIQUE `static/concluded_graph.js` | `e1f17831b118ca76d35808ca4304d278af81961de56be161d20f20b3da045d0a` |
| pyPIQUE `static/visualizer.js` | `a7cc58f71ef0a887899d222fb42eb9935e04ab0ed29fc14b0ef4672abc618887` |
| PAH_Shared `static/graph_adapter.mjs` | `3c3f70cb6b567d704b236c5af1993997daf58882655e0bafcb9dedca5581a28a` |
| PAH_Shared `static/hierarchy_adapter.mjs` | `0910dd700aa7d439f22f1e0a98782198022bc8439ba23cc343761f1b3c2eace2` |
| ML_Lab `structured/object.py` | `6c5d2b840eb22fea3ad5bc4137d47bfa441bb38de5c4d003e100f265132a89fe` |
| ML_Lab `ui/structured_workbench.py` | `9314470847ace233ed8675129daf40890b4cd6965b664d56de7f483116db7d6a` |
| ML_Lab `ui/static/ml_lab_xml_structure.js` | `6dc2f0a6f64cc757d71181848e308898214e0c62034475e541d4feff03248774` |

## 5. SU-01 closure and remaining evidence

- [x] Review all three user-supplied repos; identify graph, hierarchy, presentation, UI and science boundaries.
- [x] Account for pyPIQUE's **main model explorer and standalone concluded graph viewer**, plus PAH_Shared's existing graph/hierarchy contracts.
- [x] Document neutral contract draft in `SU_01_INTERACTIVE_GRAPH_CONTRACT_DRAFT.md`.
- [x] Document extraction order, tests and compatibility matrix in `SU_02_GRAPH_EXTRACTION_HANDOFF.md`.
- [x] PAH_Shared graph/hierarchy baseline Node tests: **8 passed** in the local extracted archive.
- [ ] Obtain representative *real* pyPIQUE concluded artifact and ML_Lab structured dataset for end-to-end visual semantics; synthetic fixtures are sufficient only for a contract pilot.
- [ ] Validate pyPIQUE UI in a full browser with genuine model export, including selected node, backed graph, scenario overlays and undo/redo.
- [ ] Validate ML_Lab five-tab browser behavior, source reload/invalidation, and cross-workspace isolation in PAH.

**SU-01 is architecture only.** Proposed contracts are neither installed APIs nor decisions to migrate scientific functionality. SU-02 begins only with explicit authorization.
