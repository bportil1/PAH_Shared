# P5-17 — Shared 2D plot presentation contract (v1)

This contract establishes a read-only scientific plotting *presentation* interface in `PAH_Shared`. The producing module retains ownership of numerical values, units, ordering, filtering, source identity, uncertainty semantics, caching, and permissions. It must not be construed as a request to standardize HSQA, pyPIQUE, ML_Lab, or Code Analyzer algorithms.

```json
{
  "schema":"pah-shared.plot@1", "title":"Training energy",
  "axes":{"x":{"label":"epoch","domain":null},"y":{"label":"energy","domain":null}},
  "series":[{"id":"training","label":"Energy","kind":"line","points":[{"x":0,"y":3.1},null,{"x":2,"y":2.8}]}]
}
```

- Supported series: `line` and `scatter`. Coordinates must be finite JS numbers. `null` in a series is an explicit discontinuity; it must not be interpolated. Incoming observations are never sorted or aggregated.
- Domains are `[min,max]` and optional. If unspecified, they come from all non-null points. A constant series expands to a nonzero domain. A declared domain may clip observations; producers are responsible for disclosing that scientific choice. Line paths do not automatically clip at the plot boundary: producers should only declare axes encompassing their data until a future clipping contract is supplied.
- Bounds: 32 series; 10,000 observations per series; 50,000 overall; titles and labels are bounded. Unsupported plot types, nonfinite values, and unknown schema versions fail closed. Empty series are permitted when the producer legitimately has no observations.
- `validatePlotModel()` normalizes data; `plotViewport()` returns derived axes and count; `renderPlotSVG()` creates text-safe, offline SVG DOM nodes using `textContent` and attributes only. It does not fetch resources, write files, or depend on the host.
- Producers must identify units and other domain semantics in axis labels. Exports and interaction with underlying records remain owned by the producer; this is not a replacement for module-specific statistical/energy visualization or graph algorithms.

P5-17 will separately introduce graph and hierarchy presentation adapters, followed by opt-in module pilots and hosted/browser tests. No existing consumer is migrated by this initial patch.
