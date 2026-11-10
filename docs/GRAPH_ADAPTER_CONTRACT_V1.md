# P5-17 — Shared scientific graph presentation contract (v1)

`pah-shared.graph@1` is an **offline, read-only graph presentation contract**. The producing module owns all graph science: node and edge meanings, MI/PMI values, probabilities, provenance, labels, graph construction, and layout. This adapter does not compute an automatic layout or infer edge direction/weights.

```json
{"schema":"pah-shared.graph@1","title":"MI network", "nodes":[{"id":"v1","label":"measure","x":0,"y":0},{"id":"h1","label":"latent","x":1,"y":0}],"edges":[{"id":"e1","source":"v1","target":"h1","directed":false,"label":"association"}]}
```

- Each node has a unique nonempty string `id`, optional bounded `label`, and finite numeric **display** coordinates `x` and `y`. Coordinates must be supplied by the producer. They are not statistical measurements.
- Each edge has a unique `id`, valid `source` and `target` node IDs, optional label and explicit optional boolean `directed` (default `false`). Direction is never inferred from adjacency or layer placement. Self-loops are retained.
- Validation rejects unknown schema versions, malformed values, duplicate IDs, dangling edges, and nonfinite coordinates. Limits: 2,000 nodes, 10,000 edges, 96-character IDs, 240-character labels/title.
- `validateGraphModel` returns normalized data; `graphViewport` returns display ranges; `renderGraphSVG` creates an SVG DOM using only `createElementNS`, `setAttribute`, and `textContent`. No external fetching, dependencies, source mutations, HTML interpretation, scientific reweighting, or built-in interaction is permitted.
- No scientific weight or metadata fields are accepted or rendered in v1. A producer may display scientifically meaningful details in its own inspector. This adapter is **not** a replacement for pyPIQUE's interactive MI graph or probability views, HSQA's analytical networks, or Code Analyzer graph algorithms.
- All source authorization, pagination, persisted layout, navigation, and export of underlying data remain with the producer. Adoption must be opt-in and separately tested in each consumer.
