# HDM-08 — Explicit Subtree Projection Contract

## Ownership and compatibility

`pah_shared.hierarchical_projection` defines the versioned, read-only
`pah-shared.hierarchical-projection-plan@1` recipe, derived child-matrix
projections, and source-bound cell lookup. The existing scalar `table-v1`,
HDM-06 detached extraction format, and HDM-07 child DataMatrix remain unchanged.
The UI implementation `hierarchical_projection_viewer.mjs` is a generic shared
consumer of four injected callbacks (`rootPreview`, `preview`, `materialize`,
`inspectCell`); it never reads files or sends requests itself.

## Recipe

```json
{
  "schema": "pah-shared.hierarchical-projection-plan@1",
  "extraction_artifact_id": "<HDM-06 artifact ID>",
  "extraction_fingerprint": "<HDM-06 fingerprint>",
  "roots": [{"root_index": 0, "row_segments": null}],
  "columns": ["attribute3", "attribute6"]
}
```

- `roots`: nonempty, ordered list of distinct HDM-06 extracted root indexes.
- `row_segments`: `null` for every child record in native order, or an
  explicitly ordered list of typed `{"index":N}` / `{"key":"K"}` segments.
  An empty list explicitly selects no records. This is *record selection*,
  not an arbitrary predicate expression or inferred event classification.
- `columns`: nonempty, unique, **ordered** attribute/property names. Nested
  objects/arrays remain nested values and retain inspectable references.
- Different extracted roots may be combined only if their full source field
  schemas are equivalent; otherwise the owner rejects the plan. Users can
  build separate projections rather than silently inventing a union.
- Identity is bound to the extraction artifact and content fingerprint. The
  shared matrix retains original source, matrix, cell and typed row paths.

The materialized result uses
`pah-shared.hierarchical-child-datamatrix@1`, with
`projection: explicit_subtree_projection`; `scope` is
`read_only_window` for paged preview or `temporary_complete` for explicit,
in-memory completion. `registered` is always `false` in HDM-08.

## Navigation and fidelity

`locate_hierarchical_projected_cell` rechecks artifact/recipe/source revision,
row identity, column identity and selected row membership before yielding a
cell to the owning module for parsing and navigation. JSON number spellings
are preserved in string payloads, including large integer and precise decimal
lexemes. Missing fields are `state=absent`; explicit JSON `null`, empty string,
and empty arrays/objects remain distinct.

No parent DataMatrix mutations, automatic flattening, file outputs, dataset
registration, calls outside the injected owner, or implicit publication occur.

## Known limitations / next milestones

- HDM-08 projections are in-memory or paged; durable export/import and project
  registration are explicitly deferred to HDM-09.
- Filtering means explicitly choosing source row identities, not complex
  query expressions or statistical classification; these are future choices.
- HDM-11 will address owner-backed streaming and deep/wide resource scaling;
  currently source root parsing and projection planning may load the complete
  detached source in memory.
- The shared projection viewer is integrated into ML_Lab's detached extraction
  panel, but live Flask/PAH-host acceptance must be performed separately.

## Focused offline tests

```bash
PYTHONPATH=src python -m pytest -q tests/test_hdm08_projection.py \
  tests/test_hdm07_hierarchical_child_matrix.py
```
