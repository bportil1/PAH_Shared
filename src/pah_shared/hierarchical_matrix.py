"""HDM-01: offline, owner-resolved hierarchical DataMatrix reference contract.

This contract describes *where* nested values live, not a new storage engine.
An owning module must authorize/resolve ``source_ref`` and ``children_ref``;
this module deliberately performs no I/O, deserialization or mutations.

The existing scalar ``table-v1`` contract remains completely unchanged.
"""

from __future__ import annotations

from copy import deepcopy
from math import isfinite
from typing import Any, Mapping


HIERARCHICAL_DATAMATRIX_SCHEMA = "pah-shared.hierarchical-datamatrix@1"
HIERARCHICAL_NODE_KINDS = frozenset(
    {"object", "array", "string", "integer", "number", "boolean", "null"}
)
_CONTAINER_KINDS = {"object", "array"}
_SCALAR_KINDS = HIERARCHICAL_NODE_KINDS - _CONTAINER_KINDS
_SAFE_INTEGER = 2**53 - 1  # An inline value must survive interchange with JavaScript.


class HierarchicalMatrixContractError(ValueError):
    """An HDM reference is malformed, ambiguous, or bound to stale source data."""


def _fail(message: str) -> None:
    raise HierarchicalMatrixContractError(message)


def _dict(value: Any, where: str) -> dict:
    if not isinstance(value, dict):
        _fail(f"{where} must be an object")
    if not all(isinstance(key, str) for key in value):
        _fail(f"{where} must use text property names")
    return value


def _list(value: Any, where: str) -> list:
    if not isinstance(value, list):
        _fail(f"{where} must be an array")
    return value


def _id(value: Any, where: str) -> str:
    if not isinstance(value, str) or not value.strip() or "\x00" in value:
        _fail(f"{where} must be a nonempty string without NUL")
    return value


def _nonnegative(value: Any, where: str) -> int:
    if type(value) is not int or value < 0:
        _fail(f"{where} must be a nonnegative integer")
    return value


def _keys(obj: dict, allowed: set[str], required: set[str], where: str) -> None:
    extra = set(obj) - allowed
    missing = required - set(obj)
    if extra or missing:
        _fail(f"{where} has unexpected fields {sorted(extra)} or missing fields {sorted(missing)}")


def _source(value: Any, where: str) -> dict:
    source = _dict(value, where)
    _keys(source, {"owner", "artifact_id", "revision"},
          {"owner", "artifact_id", "revision"}, where)
    for key in ("owner", "artifact_id", "revision"):
        _id(source[key], f"{where}.{key}")
    return source


def _segment(value: Any, where: str) -> tuple[str, str | int]:
    segment = _dict(value, where)
    _keys(segment, {"key", "index"}, set(), where)
    if len(segment) != 1:
        _fail(f"{where} must contain exactly one of key or index")
    if "key" in segment:
        if not isinstance(segment["key"], str) or "\x00" in segment["key"]:
            _fail(f"{where}.key must be a string without NUL (empty keys are valid)")
        return "key", segment["key"]
    return "index", _nonnegative(segment["index"], f"{where}.index")


def _inline_scalar(value: Any, kind: str, where: str) -> None:
    valid = (
        type(value) is str if kind == "string" else
        (type(value) is int and abs(value) <= _SAFE_INTEGER) if kind == "integer" else
        (type(value) in (int, float) and isfinite(value)
         and (type(value) is not int or abs(value) <= _SAFE_INTEGER)) if kind == "number" else
        type(value) is bool if kind == "boolean" else
        value is None
    )
    if not valid:
        _fail(f"{where} does not match {kind}; non-finite/unsafe inline numbers are not portable")


def _child_matrix_reference(ref: Any, where: str, source: dict, matrix_id: str) -> None:
    obj = _dict(ref, where)
    _keys(obj, {"source", "matrix_id", "locator"},
          {"source", "matrix_id", "locator"}, where)
    target = _source(obj["source"], f"{where}.source")
    _id(obj["matrix_id"], f"{where}.matrix_id")
    _id(obj["locator"], f"{where}.locator")
    if target == source and obj["matrix_id"] == matrix_id:
        _fail(f"{where} is a direct self-referential child matrix")


def validate_hierarchical_matrix(
    document: Mapping[str, Any], *, expected_source: Mapping[str, Any] | None = None
) -> dict:
    """Validate an HDM-01 reference and return a detached canonical copy.

    ``cells`` is a *partial* inventory: only explicitly bound source cells are
    described. ``state='absent'`` is not equivalent to an omitted binding or
    a present ``null`` value. Each present binding anchors one root node.

    ``nodes`` is a potentially partial materialization of each rooted tree:
    unexplored containers have an opaque ``children_ref``. Thus no entire
    nested payload or dataset needs to be materialized to validate a root.
    Every included node must have its parent included (the future paged-node
    API in HDM-03 will define pages independently).

    ``expected_source`` is supplied by the authoritative owner when resolving
    a saved reference, not blindly inferred from an untrusted document.
    """
    doc = deepcopy(_dict(document, "document"))
    _keys(doc, {"schema", "source", "matrix_id", "cells", "nodes"},
          {"schema", "source", "matrix_id", "cells", "nodes"}, "document")
    if doc["schema"] != HIERARCHICAL_DATAMATRIX_SCHEMA:
        _fail("Unsupported hierarchical DataMatrix schema")
    source = _source(doc["source"], "source")
    matrix_id = _id(doc["matrix_id"], "matrix_id")
    if expected_source is not None and source != _source(expected_source, "expected_source"):
        _fail("Hierarchical DataMatrix source revision/identity is stale or foreign")

    cells = _list(doc["cells"], "cells")
    nodes = _list(doc["nodes"], "nodes")
    seen_cells: set[tuple[str, str]] = set()
    roots: dict[str, tuple[str, str]] = {}
    for i, cell in enumerate(cells):
        where = f"cells[{i}]"
        cell = _dict(cell, where)
        _keys(cell, {"row_id", "column_id", "state", "root_id", "source_ref"},
              {"row_id", "column_id", "state"}, where)
        row_id = _id(cell["row_id"], f"{where}.row_id")
        col_id = _id(cell["column_id"], f"{where}.column_id")
        key = (row_id, col_id)
        if key in seen_cells:
            _fail(f"Duplicate cell binding for row {row_id!r}, column {col_id!r}")
        seen_cells.add(key)
        if cell["state"] == "absent":
            if "root_id" in cell or "source_ref" in cell:
                _fail(f"{where} absent cell cannot have a root or value reference")
        elif cell["state"] == "present":
            for field in ("root_id", "source_ref"):
                _id(cell.get(field), f"{where}.{field}")
            rid = cell["root_id"]
            if rid in roots:
                _fail(f"Root node {rid!r} belongs to multiple cells")
            roots[rid] = key
        else:
            _fail(f"{where}.state must be present or absent")

    node_by_id: dict[str, dict] = {}
    for i, node in enumerate(nodes):
        where = f"nodes[{i}]"
        node = _dict(node, where)
        _keys(node, {"id", "parent_id", "segment", "kind", "label", "child_count",
                     "children_ref", "inline_value", "child_matrix_ref"},
              {"id", "parent_id", "kind"}, where)
        nid = _id(node["id"], f"{where}.id")
        if nid in node_by_id:
            _fail(f"Duplicate node ID: {nid}")
        node_by_id[nid] = node
        parent = node["parent_id"]
        if parent is not None:
            _id(parent, f"{where}.parent_id")
            _segment(node.get("segment"), f"{where}.segment")
        elif "segment" in node:
            _fail(f"{where} root must not contain a path segment")
        kind = node["kind"]
        if kind not in HIERARCHICAL_NODE_KINDS:
            _fail(f"{where}.kind is unsupported")
        if "label" in node:
            if not isinstance(node["label"], str) or "\x00" in node["label"]:
                _fail(f"{where}.label must be text without NUL")
        elif parent is None:
            # The root label is assigned using the cell's column ID below.
            pass
        else:
            segment = node["segment"]
            node["label"] = segment["key"] if "key" in segment else f"[{segment['index']}]"
        if kind in _CONTAINER_KINDS:
            if "inline_value" in node:
                _fail(f"{where} container payloads must remain owner-resolved")
            if "child_count" in node:
                _nonnegative(node["child_count"], f"{where}.child_count")
            if "children_ref" in node:
                _id(node["children_ref"], f"{where}.children_ref")
            if "child_matrix_ref" in node:
                _child_matrix_reference(node["child_matrix_ref"],
                                        f"{where}.child_matrix_ref", source, matrix_id)
        else:
            if any(k in node for k in ("child_count", "children_ref", "child_matrix_ref")):
                _fail(f"{where} scalar nodes cannot own children or child matrices")
            if "inline_value" in node:
                _inline_scalar(node["inline_value"], kind, f"{where}.inline_value")

    if {nid for nid, node in node_by_id.items() if node["parent_id"] is None} != set(roots):
        _fail("Root nodes must correspond exactly to present cell bindings")
    for root_id, (_, column_id) in roots.items():
        node_by_id[root_id].setdefault("label", column_id)

    siblings: set[tuple[str, str, str | int]] = set()
    actual_children: dict[str, int] = {}
    for nid, node in node_by_id.items():
        parent_id = node["parent_id"]
        if parent_id is None:
            continue
        if parent_id not in node_by_id:
            _fail(f"Missing parent {parent_id!r} for node {nid!r}")
        parent = node_by_id[parent_id]
        stype, value = _segment(node["segment"], f"node[{nid}].segment")
        if (parent["kind"], stype) not in (("object", "key"), ("array", "index")):
            _fail(f"Node {nid!r} has a segment incompatible with its parent kind")
        if stype == "index" and "child_count" in parent and value >= parent["child_count"]:
            _fail(f"Array child index {value} is outside parent {parent_id!r} child_count")
        skey = parent_id, stype, value
        if skey in siblings:
            _fail(f"Duplicate structural child segment under parent {parent_id!r}")
        siblings.add(skey)
        actual_children[parent_id] = actual_children.get(parent_id, 0) + 1

    # Iterative ancestry checks avoid recursive stack limits and detect cycles
    # without eagerly traversing any owner-backed children.
    reached_root: dict[str, str] = {}
    for nid in node_by_id:
        if nid in reached_root:
            continue
        chain: list[str] = []
        visiting: set[str] = set()
        cursor = nid
        while cursor not in reached_root:
            if cursor in visiting:
                _fail(f"Cyclic parent references detected at node {cursor!r}")
            visiting.add(cursor)
            chain.append(cursor)
            parent_id = node_by_id[cursor]["parent_id"]
            if parent_id is None:
                reached_root[cursor] = cursor
                break
            cursor = parent_id
        root = reached_root[cursor]
        for item in chain:
            reached_root[item] = root
        if root not in roots:
            _fail(f"Node {nid!r} is not anchored to a present cell")

    for nid, node in node_by_id.items():
        if node["kind"] not in _CONTAINER_KINDS:
            continue
        loaded = actual_children.get(nid, 0)
        if "child_count" not in node and "children_ref" not in node:
            _fail(f"Container node {nid!r} needs child_count or children_ref")
        if "child_count" in node:
            reported = node["child_count"]
            if loaded > reported:
                _fail(f"Container node {nid!r} has more loaded children than child_count")
            if loaded < reported and "children_ref" not in node:
                _fail(f"Container node {nid!r} is incomplete without children_ref")
    return doc


def hierarchical_node_path(document: Mapping[str, Any], node_id: str) -> dict:
    """Find a loaded node's typed path and canonical JSON Pointer, without I/O.

    Path segments are *relative to the containing cell*, not inferred from
    display labels, slash-containing column headers, or application paths.
    An array index stays distinguishable from an object property named '0'.
    """
    doc = validate_hierarchical_matrix(document)
    nodes = {n["id"]: n for n in doc["nodes"]}
    _id(node_id, "node_id")
    if node_id not in nodes:
        _fail(f"Unknown or unloaded node: {node_id}")
    parts: list[dict] = []
    current = nodes[node_id]
    while current["parent_id"] is not None:
        parts.append(current["segment"])
        current = nodes[current["parent_id"]]
    parts.reverse()
    pointer = "".join("/" + (str(p["index"]) if "index" in p else
                         p["key"].replace("~", "~0").replace("/", "~1"))
                      for p in parts)
    return {
        "source": deepcopy(doc["source"]),
        "matrix_id": doc["matrix_id"],
        "cell": next({"row_id": c["row_id"], "column_id": c["column_id"]}
                     for c in doc["cells"] if c.get("root_id") == current["id"]),
        "node_id": node_id,
        "segments": deepcopy(parts),
        "json_pointer": pointer,
    }
