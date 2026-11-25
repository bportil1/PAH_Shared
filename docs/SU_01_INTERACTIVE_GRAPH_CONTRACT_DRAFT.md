# SU-01 — Draft neutral interactive graph view contract

**Status: PROPOSAL / NOT AN IMPLEMENTED API.** This spec is an architecture handoff
for SU-02. It does not revise or deprecate `pah-shared.graph@1` or
`pah-shared.hierarchy@1`. This is a **presentation contract**, independent from
ML_Lab's `StructuredObject` scientific/observation contract.

## 1. Proposed boundary

The existing graph@1 is deliberately static, coordinate-owned and has no
scientific metadata. Interactive visualization requires separate **view state**
and **scientific overlays**. Rather than silently adding fields that graph@1
would ignore, introduce a separate, explicitly versioned opt-in schema (working
name `pah-shared.graph-view@1`). Do not finalize its wire format or public JS API
until SU-02 tests prove compatibility with both original viewers.

Conceptual consumer-projected view (illustrative, **not** the accepted API):

```json
{
  "schema": "pah-shared.graph-view@1",
  "view_id": "source-hierarchy",
  "source_revision": "sha256:verified-in-owner-module",
  "graph_role": "source_structure",
  "nodes": [{"id": "root", "label": "Root", "kind": "object", "group": "depth:0"}],
  "edges": [],
  "display": {"layout": "hierarchical", "coverage": {
    "total_nodes": 1, "rendered_nodes": 1,
    "total_edges": 0, "rendered_edges": 0,
    "scope": "exhaustive"
  }},
  "overlays": {"nodes": {}, "edges": {}}
}
```

**This is view metadata only.** `source_revision` is supplied after *owner-side*
verification; PAH_Shared does not hash, authenticate, authorize, load or prove
provenance of source data. A display view must not duplicate or replace the
original scientific graph/document.

## 2. Required concepts to settle and test in SU-02

| Concept | Required semantics |
|---|---|
| Identity | Nonempty stable node IDs and edge IDs. Include `view_id`, `source_revision` on selections to prevent stale inspector overlays. Duplicate/dangling IDs rejected rather than skipped. |
| Graph role | `source_structure`, `statistical_association`, `probabilistic_model`, or an explicit consumer-defined presentation role. Role is **declared**, never inferred from edges. Consumers own semantics. |
| Edge direction | Every edge carries an explicit boolean `directed`. Allow mixed directed/undirected graphs **in the display layer** without coercing scientific topology. Reject unknown relation kinds only when consumer requests strict capability checks. |
| Source metadata | Owner supplies canonical references (e.g. XML path, AST node ID) to a separate inspector payload. Viewer uses display IDs to emit selection events, never parses source-specific paths. |
| Layout | Explicit recorded positions or a deterministic *display-only* tree/layer/graph layout strategy; no recovered statistical structure, probabilistic factorization or learned graph is implied by a layout. No arbitrary layout algorithm forced on cyclic graphs. |
| Interaction | Shared `mount`, `update`, `destroy`, `fit`, zoom/pan, hit selection, keyboard focus, graph/table selection bridge, highlight/collapse/view state. The same core implementation must be consumed by pyPIQUE and ML_Lab. |
| Scientific overlay | Owner-provided metric descriptors keyed by original IDs: name, value, unit, estimator/method, support, availability/status, source revision. No client-side computation or assumption that `null` equals zero. |
| Structural experiment | Owner sends named *candidate* display views/overlays and audited changed-node/edge IDs. Viewer may compare and highlight; it never executes or commits pruning/flattening. |
| Source coverage | Count complete source nodes/edges separately from visible nodes/edges. Declare `exhaustive`, `sampled`, `filtered`, `collapsed`, or `page`; declare sampling seed/filters where applicable. A layer summary is never silently presented as original nodes. |
| Security | No user strings via `innerHTML`; DOM text and safe attributes only. No dynamic fetching, URLs, filesystem, localStorage/sessionStorage assumptions, or database access inside shared core. Consumers explicitly own authorized data retrieval and persistence. |
| Accessibility | Keyboard select/focus, readable aria labels, visible focus, status of selected node or edge, and predictable navigation in dense graphs. Structured fallback tables remain operable. |
| Budgets | Explicit render caps and workload limits, fail-closed validation, never claim unrendered scientific data was deleted. Distinguish scientific input limit from DOM rendering budget. Existing graph@1 and hierarchy@1 limits remain unchanged. |

### Selection / rendering separation

The shared viewer should emit neutral events such as
`onSelect({view_id,source_revision,kind:'node'|'edge',id})` and
`onViewportChange(...)`; actual API names will be determined in SU-02.
A pyPIQUE adapter may retrieve recorded diagnostic/evaluation details, while
an ML_Lab adapter may retrieve branch variance/MI/CMI and support from a
previously computed analysis report. Neither dependency belongs in PAH_Shared.

### Overlays and numerical meaning

- A *display-only metric* must distinguish its scientific estimand and units:
  variance in original units squared, Shannon information in bits or nats,
  signed legacy PMI-like scores, or conditional probabilities are **not
  interchangeable**.
- `unavailable`, `insufficient_support`, `pending`, and `measured` must be
  distinct. In particular, no data means no numeric heatmap estimate.
- Display trace/reachability, statistical association, probabilistic model
  relationship, and source parent-child are different edge roles.
- Derived candidate pruning/flattening requires a separate source-side
  transformation record. Viewer highlight must never mutate the original
  structure or invent per-branch variance captured.

## 3. Planned display layers

The initial shared implementation should support independently selectable
views (not graph unions by default):

1. **Original source structure**: XML/JSON tree or forest, AST, DAG or general
   graph as explicitly supplied. For graphs without unique parents, disable
   tree-only expansion/tracing unless a projection is explicitly requested.
2. **Statistical association graph**: measured MI, CMI, or other estimates with
   explicit sampling/estimator metadata and bounded visible edges.
3. **Probabilistic model graph**: recorded/declared factorization and parameter
   associations, separate from observed structure and empirical MI.
4. **Candidate transformation overlays**: provenance-tagged preview of removed,
   aggregated or preserved branches, compared with the immutable baseline.

pyPIQUE's concluded main and learned-backing views follow the same separation;
its domain-specific model roles and signed relationship meaning remain in its
own projections and inspector.

## 4. Backwards compatibility decision gates (not yet approved)

- Existing `pah-shared.graph@1` and `.hierarchy@1` public APIs and tests must
  continue passing byte-for-byte semantic assertions.
- The new view is **opt-in**, not a silent reinterpretation of graph@1.
- pyPIQUE must preserve its existing `PiqueNetworkExplorer` mount/update and
  concluded-model scenario flows until SU-03 confirms parity; a thin adapter
  or version-pinned shared dependency may coexist with the legacy fallback.
- ML_Lab's `StructuredObject` remains scientific authority; a view projection
  must not silently trim nodes/edges or duplicate observations.
- Browser and PAH-hosted loading must use local version-pinned assets; no CDN,
  external services, shared SQLite or application-specific imports.

If a consumer cannot provide complete overlay provenance or an unambiguous
source-identity mapping, render the structural view and mark scientific
analysis **unavailable**, rather than inventing it.
