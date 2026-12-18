"""HDM-01 contract gates: all tests are local and independent of host/ML_Lab."""
from copy import deepcopy

import pytest

from pah_shared import (
    HIERARCHICAL_DATAMATRIX_SCHEMA, HierarchicalMatrixContractError,
    hierarchical_node_path, validate_hierarchical_matrix,
)
from pah_shared.table_view import TableContractError, validate_snapshot


SOURCE = {"owner": "ML_Lab", "artifact_id": "example-dataset", "revision": "sha256:version-1"}


def example():
    # Four record objects inside one cell. Only selected fields are loaded;
    # the authoritative owner retains the full six-field source records.
    nodes = [
        {"id": "events", "parent_id": None, "kind": "array", "label": "Events", "child_count": 4},
    ]
    for index in range(4):
        name = f"eop{index}"
        nodes += [
            {"id": name, "parent_id": "events", "segment": {"index": index},
             "kind": "object", "label": name, "child_count": 6,
             "children_ref": f"owner-token-for-{name}-fields"},
            {"id": f"{name}-id", "parent_id": name, "segment": {"key": "attribute3"},
             "kind": "string", "inline_value": name},
            {"id": f"{name}-result", "parent_id": name, "segment": {"key": "attribute6"},
             "kind": "array", "child_count": 1},
            {"id": f"{name}-message", "parent_id": f"{name}-result", "segment": {"index": 0},
             "kind": "string", "inline_value": "TEST passed." if index == 3 else "TEST Failed."},
        ]
    return {
        "schema": HIERARCHICAL_DATAMATRIX_SCHEMA,
        "source": deepcopy(SOURCE),
        "matrix_id": "original-root",
        "cells": [
            {"row_id": "row-0", "column_id": "Events", "state": "present",
             "root_id": "events", "source_ref": "opaque:cell-token"},
            {"row_id": "row-1", "column_id": "Events", "state": "absent"},
            {"row_id": "row-2", "column_id": "Events", "state": "present",
             "root_id": "null-cell", "source_ref": "opaque:null-cell"},
        ],
        "nodes": nodes + [{"id": "null-cell", "parent_id": None, "kind": "null", "inline_value": None}],
    }


def rejects(mutator, message=None):
    doc = example()
    mutator(doc)
    with pytest.raises(HierarchicalMatrixContractError, match=message):
        validate_hierarchical_matrix(doc)


def test_sparse_complete_and_partial_nested_contract_is_lossless_and_detached():
    original = example()
    clone = deepcopy(original)
    result = validate_hierarchical_matrix(original, expected_source=SOURCE)
    assert result["schema"] == HIERARCHICAL_DATAMATRIX_SCHEMA
    assert len(result["nodes"]) == 18  # root + 4x4 + explicit null root
    assert result["cells"][1]["state"] == "absent"
    assert result["nodes"][-1]["inline_value"] is None
    assert result["nodes"][1]["label"] == "eop0"
    assert result["nodes"][2]["label"] == "attribute3"  # default local key label
    assert original == clone
    result["source"]["revision"] = "changed"
    assert original["source"] == SOURCE


def test_pointer_escaping_typed_indexes_and_owner_root_binding():
    doc = example()
    doc["nodes"].append({"id": "odd-key", "parent_id": "eop0",
                         "segment": {"key": "0/a~b"}, "kind": "string", "inline_value": "ok"})
    path = hierarchical_node_path(doc, "odd-key")
    assert path["json_pointer"] == "/0/0~1a~0b"
    assert path["segments"] == [{"index": 0}, {"key": "0/a~b"}]
    assert path["cell"] == {"row_id": "row-0", "column_id": "Events"}
    assert path["source"] == SOURCE
    nested = hierarchical_node_path(doc, "eop2-message")
    assert nested["json_pointer"] == "/2/attribute6/0"
    assert hierarchical_node_path(doc, "events")["json_pointer"] == ""


def test_revision_bound_authorization_and_invalid_schema():
    doc = example()
    with pytest.raises(HierarchicalMatrixContractError, match="stale or foreign"):
        validate_hierarchical_matrix(doc, expected_source={**SOURCE, "revision": "v2"})
    doc["schema"] = "table-v1"
    with pytest.raises(HierarchicalMatrixContractError, match="Unsupported"):
        validate_hierarchical_matrix(doc)


def test_absent_and_null_cannot_be_confused():
    rejects(lambda d: d["cells"][1].update(root_id="oops"), "absent")
    rejects(lambda d: d["cells"][2].update(state="absent"), "absent")
    rejects(lambda d: d["cells"].append(deepcopy(d["cells"][0])), "Duplicate cell")
    rejects(lambda d: d["cells"][0].update(root_id="null-cell"), "multiple cells")
    rejects(lambda d: d["cells"][0].pop("source_ref"), "source_ref")


def test_bad_parents_cycles_and_duplicate_structural_occurrences():
    rejects(lambda d: d["nodes"][1].update(parent_id="not-found"), "Missing parent")
    rejects(lambda d: d["nodes"].append(deepcopy(d["nodes"][0])), "Duplicate node")
    rejects(lambda d: d["nodes"][1].update(segment={"index": True}), "nonnegative")
    rejects(lambda d: d["nodes"][1].update(segment={"index": 4}), "outside")
    rejects(lambda d: d["nodes"][1].update(segment={"key": "x"}), "incompatible")
    rejects(lambda d: d["nodes"][2].update(segment={"key": "attribute6"}), "Duplicate structural")
    # A cycle among otherwise well-typed objects is rejected, not walked forever.
    def make_cycle(doc):
        doc["nodes"] += [
            {"id": "cycle-a", "parent_id": "cycle-b", "segment": {"key": "a"},
             "kind": "object", "child_count": 1},
            {"id": "cycle-b", "parent_id": "cycle-a", "segment": {"key": "b"},
             "kind": "object", "child_count": 1},
        ]
    rejects(make_cycle, "Cyclic")


def test_incomplete_containers_need_an_owner_reference():
    rejects(lambda d: d["nodes"][1].pop("children_ref"), "incomplete")
    rejects(lambda d: d["nodes"][0].update(child_count=3), "outside")
    rejects(lambda d: d["nodes"][2].update(child_count=1), "scalar")
    rejects(lambda d: d["nodes"][1].update(inline_value={"attribute3": "eop0"}), "owner-resolved")
    rejects(lambda d: d["nodes"][1].update(child_count=-1), "nonnegative")


def test_numeric_type_safety_and_duplicate_key_policy():
    rejects(lambda d: d["nodes"][2].update(inline_value={"x": 1}), "does not match")
    rejects(lambda d: d["nodes"][2].update(inline_value=float("nan")), "does not match")
    doc = example()
    doc["nodes"].append({"id": "large-integer", "parent_id": "eop0",
                         "segment": {"key": "very_large"}, "kind": "integer",
                         "inline_value": 2**53})
    with pytest.raises(HierarchicalMatrixContractError, match="unsafe"):
        validate_hierarchical_matrix(doc)
    # The large integer may instead remain owner-resolved without precision loss.
    del doc["nodes"][-1]["inline_value"]
    assert validate_hierarchical_matrix(doc)["nodes"][-1]["kind"] == "integer"
    rejects(lambda d: d["nodes"][2].update(kind="nonsense"), "unsupported")


def test_direct_child_matrix_self_reference_forbidden_external_is_owner_resolved():
    def self_link(doc):
        doc["nodes"][0]["child_matrix_ref"] = {
            "source": SOURCE, "matrix_id": doc["matrix_id"], "locator": "self"}
    rejects(self_link, "self-referential")
    doc = example()
    doc["nodes"][0]["child_matrix_ref"] = {
        "source": {"owner": "ML_Lab", "artifact_id": "related-table", "revision": "v7"},
        "matrix_id": "xml-record-children", "locator": "verified-relational-link"}
    assert validate_hierarchical_matrix(doc)["nodes"][0]["child_matrix_ref"]["locator"] == "verified-relational-link"


def test_no_depth_or_total_node_ceiling_in_schema():
    doc = example()
    # Deep chain with no Python recursion, owner-resolved leaf data.
    doc["nodes"][1]["child_count"] = 7
    parent = "eop0"
    for i in range(1300):
        node_id = f"deep-{i}"
        doc["nodes"].append({"id": node_id, "parent_id": parent,
                             "segment": {"key": f"level{i}"}, "kind": "object",
                             "child_count": 1})
        parent = node_id
    # Terminal object has one string child (the chain is complete from here).
    doc["nodes"].append({"id": "deep-leaf", "parent_id": parent,
                         "segment": {"key": "leaf"}, "kind": "string", "inline_value": "yes"})
    assert validate_hierarchical_matrix(doc)["nodes"][-1]["inline_value"] == "yes"
    path = hierarchical_node_path(doc, "deep-leaf")
    assert path["segments"][0] == {"index": 0}
    assert path["segments"][-1] == {"key": "leaf"}


def test_table_v1_remains_scalar_not_hdm():
    legacy = {
        "schema_version": "1.0", "source": deepcopy(SOURCE),
        "columns": [{"id": "Events", "title": "Events", "kind": "text"}],
        "rows": [{"id": "row-0", "values": {"Events": '[{"attribute6":[]}]'}}],
    }
    assert validate_snapshot(legacy)["rows"][0]["values"]["Events"].startswith("[")
    legacy["rows"][0]["values"]["Events"] = [{"attribute6": []}]
    with pytest.raises(TableContractError, match="text or null"):
        validate_snapshot(legacy)
