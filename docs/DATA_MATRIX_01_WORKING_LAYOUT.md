# DATA matrix foundation — non-destructive layout and extraction

This additive Python contract extends the existing table-v1 snapshot without
changing its presentation contract, browser assets or existing consumers.
PAH_Shared owns basic reusable matrix operations; the producing module still
owns source access, revision verification, authorization and persistence.

## Workflow

```python
from pah_shared import (
    profile_matrix_columns, grouped_matrix_columns,
    matrix_extraction_plan, extract_matrix,
)

# snapshot is the owner's verified COMPLETE table-v1 snapshot.
profiles = profile_matrix_columns(snapshot)
proposed_order = grouped_matrix_columns(snapshot, by="statistical_type")
# After the user's explicit final selection/order:
plan = matrix_extraction_plan(snapshot, column_ids=proposed_order)
result = extract_matrix(snapshot, plan)
# The owner may now persist result under a NEW artifact identity.
```

`profile_matrix_columns` returns exact counts over the complete supplied source,
not a visible page, including unique values, nulls, absent cells, missing rate,
cardinality among observed values, constants and dominant-state proportion.
Near-constant means more than one observed state with >=95% in one state; this
is advisory, not an exclusion rule. All-missing and empty columns are not
reported as constant. Empty-population rates are `None`.

An optional column `statistical_type` declares statistical meaning separately
from the table storage `kind`. Integer and number do not imply discrete or
continuous; undeclared meaning remains `unspecified` (Boolean defaults to
binary). The owner can supply nominal, ordinal, count, duration, timestamp and
other compatible declarations. These declarations are not value conversions or
proof of units, ordering semantics or time validity. Grouping is stable within
first-encountered groups; missing declarations group by storage kind. It does
not implicitly modify source order or remove any constant/identifier column.

The versioned extraction plan records the owner/source revision and explicit
column IDs, and optionally ordered row IDs. `None` for rows means all complete
source rows in their original order. Display-only sorting, search, filters and
pagination are never silently materialized. An explicit row-ID list can instead
finalize a filtered or reordered row selection. A plan cannot extract hidden
columns or unknown/duplicate IDs, or bypass the source export capability.
Server windows must be resolved by their owner to a complete source first.
The result preserves raw values and absent vs explicit null cells, ordered
column metadata and row IDs, and plan provenance. It does not masquerade as a
newly verified table-v1 source. The owner assigns its persisted artifact ID
and revision. No files or databases are modified by these operations.

## Boundaries and follow-up

The existing table-v1 scalar types, safe numeric range and presentation page
rules still apply. This foundation introduces no new operation-size cap. It
works in memory on complete snapshots; streaming and owner-backed extraction
for larger inputs are follow-up work. The source revision is owner-supplied;
this API checks the revision identity but does not independently hash files.

No browser UI, CSV serialization, cell editing, dtype conversion, manual
start/end duration derivation or ML_Lab adapter change is included yet.
Those should extend this contract without forcing scientific engines into
PAH_Shared. Existing owner-managed matrix editors and their save paths are
unchanged. In particular, the next duration operation must use explicitly
selected start/end columns and units, preserve original timestamps, and flag
invalid/missing/ambiguous intervals without guessing rollover. The final owner
export must reflect the explicitly finalized transformed order and values.
