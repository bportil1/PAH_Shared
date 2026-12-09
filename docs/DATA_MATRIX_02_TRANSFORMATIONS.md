# DATA-MATRIX-02 — Working matrix transformations

This additive backend follows DATA-MATRIX-01. The owner opts in through the
complete table-v1 snapshot's `capabilities.transform: true` AND `export: true`.
Existing owners do not need to change anything; an ordinary read-only matrix
is not automatically transformable. This capability authorizes **derived**
operations, not writing to the source, and is separate from native cell editing.
No host, ML engine, filesystem or network dependency is introduced.

## Workflow

1. Construct an ordered operation list against the source's stable IDs.
2. Call `preview_matrix_transformations(source, operations)`. The distinct
   transient snapshot supports DATA-MATRIX-01 profiling and grouping, contains
   all visible rows/columns (not a display page), and resets display filters,
   formatted values and pagination. Hidden source values are not returned.
3. Finalize with `matrix_transformation_plan(source, operations=operations,
   column_ids=ordered_ids, row_ids=optional_ordered_row_ids)`.
4. Call `extract_transformed_matrix(source, plan)` to replay against the
   original owner/artifact/revision and materialize exact selected raw values,
   order, metadata, recipe and full-cohort diagnostics. The caller owns the
   new persistent artifact and must assign its identity/revision.

The preview is not a registered artifact and disables ordinary export; the
new plan is necessary to retain transformation provenance. Preview and replay
are isolated deep copies. Reordering/selection is explicit; view state does
not implicitly remove data. Owner revisions must change when source data or
schema changes. No filesystem writes or CSV serializer are added in this phase.

## Supported operations

- `rename_column`: `column_id`, `title`; stable ID is unchanged.
- `declare_type`: `column_id`, `statistical_type`; compatible declaration,
  not storage coercion or inference. Cannot relabel a derived duration.
- `set_cells`: `edits` list of `{row_id, column_id, value}`; validate existing
  storage kind and stable visible IDs. Duplicate edits in a batch are rejected.
- `derive_duration`: explicitly selected columns, output ID/title, mode, units,
  and negative policy. Duplicate output IDs or titles are rejected.

Example operation (JSON):

```json
{
  "op": "derive_duration",
  "start_column": "start_time",
  "end_column": "end_time",
  "column_id": "elapsed_seconds",
  "title": "Elapsed seconds",
  "input_mode": "timestamp",
  "unit": "seconds",
  "negative_policy": "missing"
}
```

`input_mode` is either `timestamp` (ISO date and time, optional explicit UTC
offset or Z) or `time_of_day` (ISO clock time without date or offset). Source
columns must have text storage and either the corresponding declared semantic
type or unspecified semantics. Fractional seconds up to microsecond precision
are supported. Timestamp pairs with explicit offsets are compared as instants
in UTC; naive pairs are wall-clock differences, with no inferred time zone or
DST correction. Mixed aware/naive pairs, invalid values and explicit nulls
produce null and row-ID diagnostics; absent source cells remain absent.
Timestamp mode handles date changes directly. `time_of_day` mode does not infer
rollover: `missing` flags negative intervals and produces null, `keep` explicitly
retains signed differences, and `next_day` explicitly adds one day to negative
clock-only intervals. Equal endpoints produce zero. No multi-day clock-only
inference. Units: milliseconds, seconds, minutes, hours. Output uses finite
numeric values, statistical type `duration`, units and derivation metadata.

Edit source cells before deriving their duration. Editing a duration or its
inputs after derivation is rejected; rebuild the ordered recipe instead.
No automatic matching of column names, timestamp coercion, imputation, source
mutation, or UI changes. This backend assumes a complete in-memory snapshot;
owner-backed large-data workflows remain for integration. Diagnostics refer to
all evaluated source rows, even if the final extraction selects a subset.

## Acceptance

`PYTHONPATH=src python -m pytest -q tests/test_matrix_working.py tests/test_matrix_transform.py`

Tests cover non-destructive preview/replay, grouping and exact extraction,
explicit permission, hidden columns, stale revisions, invalid operations,
missing/absent distinction, time zones, midnight, fractional seconds, units,
negative policies, and stable-ID edits.
