# HDM-00 — PAH_Shared baseline gate

**Snapshot:** `PAH_Shared-main(1)(1).zip` (uploaded 2026-12-18).
**ZIP SHA-256:** `86bd3a2f483e7e34a4516c1e6c8bc6ecd91e196bb502abcd37abe4b1ebde50c6`.
**Sprint status:** HDM-00 only. No hierarchical DataMatrix API or UI introduced.

## Current contracts

- `pah_shared.table_view.validate_snapshot` uses scalar `schema_version=1.0`. Cell kinds are text/number/integer/boolean or null; objects and arrays are rejected. A serialized JSON string remains text.
- `select_view` distinguishes owner-provided windows from complete local snapshots. It makes absent and explicit null equivalent **in scalar table-v1 projections**, so HDM-01 must store missingness separately rather than repurpose table-v1.
- Column titles may contain slash-delimited paths. Those titles do **not** establish parent-child record relationships.
- `pah_shared/static/hierarchy_adapter.mjs` is a separate graph-oriented hierarchy presentation adapter, not a structural DataMatrix contract.
- Existing table-v1 fixtures and tests remain unchanged. A versioned structured-cell / owner reference must be added *alongside* them in HDM-01, not injected as arbitrary non-scalar `row.values`.

## HDM-01 gate / non-goals

A structured reference will need source owner/artifact/revision, row and column identities, typed node IDs and path segments, local labels, ordered array positions, and authorized child resolution. Reject stale/foreign refs, duplicate IDs, cycles and unsupported cell shapes. Keep read-only projection separate from materialization. No implicit file or network reads.

**Run offline from repository root:**

```bash
PYTHONPATH=src python -m pytest -q tests/test_hdm00_scalar_gate.py tests/test_table_view.py tests/test_matrix_working.py tests/test_matrix_delimited.py
node --test tests/test_hierarchy_adapter.mjs tests/test_table_view.mjs
```
