"""Explicit, replayable derived-matrix operations; no source or filesystem writes."""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, time, date
from hashlib import sha256
import json
import re

from .matrix_working import (_complete, _visible, _statistical_type,
                             matrix_extraction_plan, extract_matrix)
from .table_view import TableContractError, _required_id, _required_title, _cell, validate_snapshot

MATRIX_TRANSFORM_PLAN_SCHEMA = "pah-shared.matrix-transform-plan@1"
MATRIX_TRANSFORM_PREVIEW_SCHEMA = "pah-shared.matrix-transform-preview@1"
MATRIX_TRANSFORM_EXTRACTION_SCHEMA = "pah-shared.matrix-transform-extraction@1"

_UNITS = {"milliseconds": 1000, "seconds": 1_000_000, "minutes": 60_000_000, "hours": 3_600_000_000}
_DAY_MICROSECONDS = 86_400_000_000


def _microseconds(delta):
    return delta.days * _DAY_MICROSECONDS + delta.seconds * 1_000_000 + delta.microseconds
_TIME_PATTERN = r"\d{2}:\d{2}(?::\d{2}(?:\.\d{1,6})?)?"
_TIMESTAMP_PATTERN = rf"\d{{4}}-\d{{2}}-\d{{2}}[T ]{_TIME_PATTERN}(?:Z|[+-]\d{{2}}:\d{{2}})?"


def _fields(obj, required, where):
    if not isinstance(obj, dict) or set(obj) != set(required):
        raise TableContractError(f"Invalid {where} fields; expected {', '.join(required)}")


def _column(s, cid):
    if not isinstance(cid, str) or cid not in _visible(s):
        raise TableContractError(f"Unknown or hidden column: {cid!r}")
    return _visible(s)[cid]


def _parse(value, mode):
    if not isinstance(value, str):
        raise ValueError("Expected temporal text")
    # Normalize fractional seconds for the Python 3.10 fromisoformat grammar.
    if mode == "timestamp":
        if not re.fullmatch(_TIMESTAMP_PATTERN, value, flags=re.ASCII):
            raise ValueError("Expected ISO timestamp")
        offset = re.search(r"([+-])(\d{2}):(\d{2})$", value)
        if offset and (int(offset[2]) >= 24 or int(offset[3]) >= 60):
            raise ValueError("Invalid UTC offset")
        value = re.sub(r"\.(\d{1,6})", lambda m: "." + m[1].ljust(6, "0"), value)
        return datetime.fromisoformat(value[:-1] + "+00:00" if value.endswith("Z") else value)
    if not re.fullmatch(_TIME_PATTERN, value, flags=re.ASCII):
        raise ValueError("Expected ISO time of day without offset")
    value = re.sub(r"\.(\d{1,6})", lambda m: "." + m[1].ljust(6, "0"), value)
    return datetime.combine(date(2000, 1, 1), time.fromisoformat(value))


def _duration(s, op):
    _fields(op, ("op", "start_column", "end_column", "column_id", "title", "input_mode", "unit", "negative_policy"), "derive_duration")
    start, end = op["start_column"], op["end_column"]
    a, b = _column(s, start), _column(s, end)
    if start == end:
        raise TableContractError("Duration requires distinct start and end columns")
    mode, unit, policy = op["input_mode"], op["unit"], op["negative_policy"]
    if mode not in ("timestamp", "time_of_day") or not isinstance(unit, str) or unit not in _UNITS:
        raise TableContractError("Unsupported temporal input mode or duration unit")
    if policy not in ("missing", "keep", "next_day") or (policy == "next_day" and mode != "time_of_day"):
        raise TableContractError("Invalid negative duration policy")
    for c in (a, b):
        if c["kind"] != "text" or _statistical_type(c) not in ("unspecified", mode):
            raise TableContractError("Duration sources must be compatible temporal text columns")
    cid = _required_id(op["column_id"], "duration.column_id")
    title = _required_title(op["title"], "duration.title")
    if cid in {c["id"] for c in s["columns"]}:
        raise TableContractError(f"Duration column ID already exists: {cid}")
    # A duplicate title is ambiguous when materializing a CSV.
    if title in {c["title"] for c in s["columns"]}:
        raise TableContractError(f"Duration column title already exists: {title}")
    counts = {k: 0 for k in ("computed", "absent", "null", "invalid", "mixed_timezone", "negative", "rollover")}
    issues = []
    for row in s["rows"]:
        v = row["values"]
        issue = None
        if start not in v or end not in v:
            issue = "absent"  # Keep absent as absent, not explicit null.
        elif v[start] is None or v[end] is None:
            issue = "null"
        else:
            try:
                left, right = _parse(v[start], mode), _parse(v[end], mode)
            except (ValueError, OverflowError):
                issue = "invalid"
            else:
                if (left.tzinfo is None) != (right.tzinfo is None):
                    issue = "mixed_timezone"
                else:
                    # Work in integral microseconds until the final unit conversion.
                    # Subtract offsets directly: UTC normalization can overflow at
                    # datetime's year boundaries even for a representable interval.
                    micros = _microseconds(right.replace(tzinfo=None) - left.replace(tzinfo=None))
                    if left.tzinfo is not None:
                        micros -= _microseconds(right.utcoffset() - left.utcoffset())
                    if micros < 0:
                        counts["negative"] += 1
                        issues.append({"row_id": row["id"], "code": "negative"})
                        if policy == "missing":
                            issue = "negative_missing"
                        elif policy == "next_day":
                            micros += _DAY_MICROSECONDS
                            counts["rollover"] += 1
                    if issue is None:
                        v[cid] = micros / _UNITS[unit]
                        counts["computed"] += 1
        if issue is not None:
            if issue != "negative_missing":
                counts[issue] += 1
                issues.append({"row_id": row["id"], "code": issue})
            if issue != "absent":
                v[cid] = None
    s["columns"].append({"id": cid, "title": title, "kind": "number", "visible": True,
                         "statistical_type": "duration", "unit": unit, "derivation": deepcopy(op)})
    return {"op": op["op"], "column_id": cid, "counts": counts, "issues": issues}


def _apply(s, op):
    if not isinstance(op, dict):
        raise TableContractError("Matrix operation must be an object")
    kind = op.get("op")
    if kind == "derive_duration":
        return _duration(s, op)
    if kind == "rename_column":
        _fields(op, ("op", "column_id", "title"), kind)
        col = _column(s, op["column_id"])
        title = _required_title(op["title"], "column.title")
        if any(c is not col and c["title"] == title for c in s["columns"]):
            raise TableContractError(f"Column title already exists: {title}")
        col["title"] = title
        return {"op": kind, "column_id": col["id"]}
    if kind == "declare_type":
        _fields(op, ("op", "column_id", "statistical_type"), kind)
        col = _column(s, op["column_id"])
        # Duration metadata describes a specific numeric derivation, not a freely mutable label.
        if "derivation" in col and op["statistical_type"] != col.get("statistical_type"):
            raise TableContractError("Cannot redeclare the type of a derived duration")
        col["statistical_type"] = op["statistical_type"]
        _statistical_type(col)
        return {"op": kind, "column_id": col["id"]}
    if kind == "set_cells":
        _fields(op, ("op", "edits"), kind)
        if not isinstance(op["edits"], list):
            raise TableContractError("edits must be a list")
        rows = {r["id"]: r for r in s["rows"]}
        seen = set()
        available = _visible(s)
        derived_inputs = {d[key] for c in s["columns"]
                          if isinstance(d := c.get("derivation"), dict)
                          for key in ("start_column", "end_column")
                          if isinstance(d.get(key), str)}
        for edit in op["edits"]:
            _fields(edit, ("row_id", "column_id", "value"), "cell edit")
            if not isinstance(edit["column_id"], str) or edit["column_id"] not in available:
                raise TableContractError("Unknown or hidden edit column")
            col = available[edit["column_id"]]
            rid, cid = edit["row_id"], col["id"]
            if not isinstance(rid, str) or rid not in rows or (rid, cid) in seen:
                raise TableContractError("Unknown or duplicate cell edit")
            if "derivation" in col:
                raise TableContractError("Cannot edit derived duration values directly")
            # Prevent later edits from silently invalidating already derived values.
            if cid in derived_inputs:
                raise TableContractError("Edit duration inputs before deriving the duration")
            _cell(edit["value"], col["kind"], f"edit[{rid}].{cid}")
            rows[rid]["values"][cid] = edit["value"]
            seen.add((rid, cid))
        return {"op": kind, "edited_cells": len(seen)}
    raise TableContractError(f"Unsupported matrix operation: {kind!r}")


def preview_matrix_transformations(snapshot: dict, operations: list) -> dict:
    """Replay a draft against all source rows; return a distinct working snapshot.

    Owner must opt in to derived transformations. This is not permission to
    write to the source. Only explicit operations affect raw data; view state
    is reset. No hidden source column can be selected as an operation input.
    """
    s = _complete(snapshot)
    if s["capabilities"].get("transform") is not True or not s["capabilities"]["export"]:
        raise TableContractError("Source does not permit derived matrix transformations")
    if not isinstance(operations, list):
        raise TableContractError("Matrix operations must be an ordered list")
    source = deepcopy(s["source"])
    ops = deepcopy(operations)
    diagnostics = [_apply(s, op) for op in ops]
    for col in _visible(s).values():
        _statistical_type(col)
    # Never let a draft masquerade as the original artifact or a registered output.
    try:
        digest = sha256(json.dumps({"replay_contract": "pah-shared.matrix-transform@2",
                                    "source": source, "operations": ops}, sort_keys=True,
                                   ensure_ascii=True, allow_nan=False).encode()).hexdigest()
    except (TypeError, ValueError) as exc:
        raise TableContractError("Matrix source and operations must be JSON serializable") from exc
    s["source"] = {"owner": source["owner"], "artifact_id": f"matrix-working:{digest}", "revision": f"sha256:{digest}"}
    s["view"] = {}
    # The draft is for inspection only. Finalize through the source-bound plan
    # so a plain v1 extraction cannot accidentally discard the recipe.
    s["capabilities"] = {"edit": False, "select": True, "export": False, "transform": False}
    # Owner-specific top-level fields need not be part of the transient contract.
    s = {k: s[k] for k in ("schema_version", "data_scope", "source", "columns", "rows", "view", "capabilities")}
    visible = _visible(s)
    s["columns"] = list(visible.values())
    s["rows"] = [{"id": r["id"], "values": {cid: v for cid, v in r["values"].items() if cid in visible}}
                 for r in s["rows"]]
    return {"schema": MATRIX_TRANSFORM_PREVIEW_SCHEMA, "source": source,
            "operations": ops, "diagnostics": diagnostics, "snapshot": validate_snapshot(s)}


def matrix_transformation_plan(snapshot: dict, *, operations: list, column_ids=None, row_ids=None) -> dict:
    """Finalize raw selection and order against the transformed working matrix."""
    preview = preview_matrix_transformations(snapshot, operations)
    working = preview["snapshot"]
    working["capabilities"]["export"] = True  # Internal replay, original owner already authorized.
    columns = list(_visible(working)) if column_ids is None else column_ids
    layout = matrix_extraction_plan(working, column_ids=columns, row_ids=row_ids)
    return {"schema": MATRIX_TRANSFORM_PLAN_SCHEMA, "source": preview["source"],
            "operations": preview["operations"], "column_ids": layout["column_ids"], "row_ids": layout["row_ids"]}


def extract_transformed_matrix(snapshot: dict, plan: dict) -> dict:
    """Replay against the original revision; return final raw values and provenance."""
    _fields(plan, ("schema", "source", "operations", "column_ids", "row_ids"), "matrix transformation plan")
    if plan["schema"] != MATRIX_TRANSFORM_PLAN_SCHEMA:
        raise TableContractError("Unsupported matrix transformation plan")
    s = _complete(snapshot)
    if plan["source"] != s["source"]:
        raise TableContractError("Matrix source revision or identity changed; rebuild the plan")
    preview = preview_matrix_transformations(s, plan["operations"])
    working = preview["snapshot"]
    working["capabilities"]["export"] = True
    layout = matrix_extraction_plan(working, column_ids=plan["column_ids"], row_ids=plan["row_ids"])
    result = extract_matrix(working, layout)
    return {"schema": MATRIX_TRANSFORM_EXTRACTION_SCHEMA,
            "provenance": {"plan": deepcopy(plan), "diagnostics": preview["diagnostics"]},
            "columns": result["columns"], "rows": result["rows"]}
