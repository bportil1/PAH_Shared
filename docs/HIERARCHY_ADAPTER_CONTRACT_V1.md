# P5-17 — Shared scientific hierarchy contract (v1)

`pah-shared.hierarchy@1` describes a **read-only hierarchy**, not a parser or navigation engine. Each producer owns the structure, node semantics, source identity, provenance, authorization, and any tree expansion behavior.

```json
{"schema":"pah-shared.hierarchy@1","title":"XML structure","nodes":[{"id":"root","parent_id":null,"label":"Document","kind":"element"},{"id":"child","parent_id":"root","label":"Record","kind":"element"}]}
```

- Supply flat `nodes` in canonical producer order. Siblings and root nodes retain their input order. Root has `parent_id: null` or omitted; all non-root parent identifiers must exist. Forests are supported.
- `id` is a unique nonempty string (at most 96 characters); optional `label` (at most 240), `kind` (at most 96); `title` (at most 240). Only these display fields are supported; no scientific values are interpreted.
- Reject duplicate IDs, missing or self parent links, cycles, unknown versions, over 5,000 nodes, and depth exceeding 64. No lazy loading or records from network.
- `validateHierarchyModel` validates and assembles lookup metadata; `hierarchyRows` returns depth-annotated preorder; `renderHierarchyDOM` creates semantic nested `<ul>/<li>` markup using `textContent` only. It performs no event handling, source modifications, or implicit expansion state management.
- Source paths, XML namespaces, MI layers, AST symbol qualification and other domain semantics must remain with the producing module. A module may add navigation/selection in its own controller, and must check authorization and lineage itself.
- This is not a replacement for ML_Lab's P5-14 hierarchy explorer, Code Analyzer AST views, or scientific graph visualizers. Adoption requires a separate consumer parity gate.
