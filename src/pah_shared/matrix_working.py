"""Opt-in, non-destructive working layouts over complete table-v1 snapshots.

Presentation state is not an extraction recipe. The owner still supplies a
verified source revision and persists the returned derived artifact, if desired.
No file I/O or scientific-engine dependency is introduced here.
"""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
from typing import Any

from .table_view import TableContractError, validate_snapshot

MATRIX_PLAN_SCHEMA = "pah-shared.matrix-extraction-plan@1"
MATRIX_EXTRACTION_SCHEMA = "pah-shared.matrix-extraction@1"

# Storage kinds are the existing table-v1 kinds. Statistical meaning is a
# separate, explicit declaration; observed cardinality alone cannot assign it.
# Numeric declarations on lossless text are metadata, not value conversion.
_STATISTICAL_TYPES = {
    "text": {"continuous", "discrete", "count", "nominal", "ordinal", "binary", "identifier", "free_text", "timestamp", "date", "time_of_day"},
    "integer": {"continuous", "discrete", "count", "nominal", "ordinal", "binary", "identifier", "duration", "timestamp"},
    "number": {"continuous", "discrete", "count", "nominal", "ordinal", "binary", "identifier", "duration", "timestamp"},
    "boolean": {"binary", "nominal"},
}


def _complete(snapshot: dict) -> dict:
    s = validate_snapshot(snapshot)
    if s["data_scope"] != "complete":
        raise TableContractError("Matrix operations require a complete owner-supplied snapshot, not a server window")
    return s


def _visible(s: dict) -> dict:
    return {c["id"]: c for c in s["columns"] if c["visible"]}


def _statistical_type(col: dict) -> str:
    kind = col["kind"]
    value = col.get("statistical_type", "binary" if kind == "boolean" else "unspecified")
    if not isinstance(value, str) or (value != "unspecified" and value not in _STATISTICAL_TYPES[kind]):
        raise TableContractError(f"Incompatible statistical_type for {col['id']}: {value!r}")
    return value


def _ids(value: Any, available: dict, where: str, *, allow_empty: bool = False) -> list[str]:
    if not isinstance(value, (list, tuple)) or (not value and not allow_empty):
        raise TableContractError(f"{where} must be an ordered list of IDs")
    result = []
    seen = set()
    for item in value:
        if not isinstance(item, str) or item not in available or item in seen:
            raise TableContractError(f"Unknown or duplicate {where} ID: {item!r}")
        seen.add(item)
        result.append(item)
    return result


def profile_matrix_columns(snapshot: dict) -> list[dict]:
    """Exact basic statistics on every supplied source row, not the display page.

    Hidden columns are excluded. Absent cells and explicit nulls are counted
    separately as well as jointly. Constant means one observed non-null state;
    missingness remains a separate diagnostic. No inferred scientific roles.
    """
    s = _complete(snapshot)
    total = len(s["rows"])
    result = []
    for cid, col in _visible(s).items():
        counts = Counter()
        absent = null = 0
        for row in s["rows"]:
            if cid not in row["values"]:
                absent += 1
            elif row["values"][cid] is None:
                null += 1
            else:
                counts[row["values"][cid]] += 1
        observed = total - absent - null
        unique = len(counts)
        dominant = max(counts.values(), default=0) / observed if observed else None
        result.append({
            "column_id": cid, "title": col["title"], "storage_kind": col["kind"],
            "statistical_type": _statistical_type(col), "row_count": total,
            "non_missing_count": observed, "missing_count": absent + null,
            "absent_count": absent, "null_count": null,
            "missing_rate": (absent + null) / total if total else None,
            "unique_count": unique, "cardinality_ratio": unique / observed if observed else None,
            "constant": unique == 1, "all_missing": total > 0 and observed == 0,
            "dominant_value_rate": dominant,
            "near_constant": unique > 1 and dominant is not None and dominant >= 0.95,
        })
    return result


def grouped_matrix_columns(snapshot: dict, *, by: str = "statistical_type", column_ids=None) -> list[str]:
    """Return a proposed ordering; stable within each group. No source mutation.

    Undeclared statistical meaning falls back to a storage-kind group. Group
    order is first occurrence, not an implicit scientific ranking.
    """
    s = _complete(snapshot)
    available = _visible(s)
    ids = list(available) if column_ids is None else _ids(column_ids, available, "column_ids")
    if by not in ("statistical_type", "storage_kind"):
        raise TableContractError("Unsupported matrix grouping")
    groups: dict[tuple[str, str], list[str]] = {}
    for cid in ids:
        col = available[cid]
        semantic = _statistical_type(col)
        key = ("statistical", semantic) if by == "statistical_type" and semantic != "unspecified" else ("storage", col["kind"])
        groups.setdefault(key, []).append(cid)
    return [cid for group in groups.values() for cid in group]


def matrix_extraction_plan(snapshot: dict, *, column_ids, row_ids=None) -> dict:
    """Explicitly finalize a proposed layout; default rows are ALL source rows.

    No view search, filters, sorting or pagination are applied implicitly.
    Passing row IDs explicitly is the way to finalize row selection/order.
    """
    s = _complete(snapshot)
    if not s["capabilities"]["export"]:
        raise TableContractError("Source does not permit matrix extraction")
    available = _visible(s)
    columns = _ids(column_ids, available, "column_ids")
    for cid in columns:
        _statistical_type(available[cid])
    rows = {r["id"]: r for r in s["rows"]}
    return {"schema": MATRIX_PLAN_SCHEMA, "source": deepcopy(s["source"]),
            "column_ids": columns,
            "row_ids": None if row_ids is None else _ids(row_ids, rows, "row_ids", allow_empty=True)}


def extract_matrix(snapshot: dict, plan: dict) -> dict:
    """Return independent raw rows/columns and provenance in finalized order.

    Never label a derived result as the unchanged source snapshot. The owner
    assigns a new artifact identity/revision when persisting this result.
    Missing keys are preserved, not converted to explicit nulls. Display-only
    formatted values are not extracted. No filesystem writes are performed.
    """
    s = _complete(snapshot)
    if not isinstance(plan, dict) or plan.get("schema") != MATRIX_PLAN_SCHEMA:
        raise TableContractError("Unsupported matrix extraction plan")
    if set(plan) != {"schema", "source", "column_ids", "row_ids"}:
        raise TableContractError("Incomplete or unknown matrix extraction plan fields")
    if plan["source"] != s["source"]:
        raise TableContractError("Matrix source revision or identity changed; rebuild the plan")
    final = matrix_extraction_plan(s, column_ids=plan["column_ids"], row_ids=plan["row_ids"])
    available = _visible(s)
    rows = {r["id"]: r for r in s["rows"]}
    ids = final["column_ids"]
    selected = list(rows) if final["row_ids"] is None else final["row_ids"]
    return {"schema": MATRIX_EXTRACTION_SCHEMA, "provenance": {"plan": final},
            "columns": [deepcopy(available[cid]) for cid in ids],
            "rows": [{"id": rid, "values": {cid: deepcopy(rows[rid]["values"][cid])
                       for cid in ids if cid in rows[rid]["values"]}} for rid in selected]}
