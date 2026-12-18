"""HDM-00 regression gate: structured cells must not silently widen table-v1."""
from copy import deepcopy
import json
from pathlib import Path

import pytest
from pah_shared.table_view import TableContractError, select_view, validate_snapshot

FIXTURE = Path(__file__).parent / "fixtures" / "table-view-v1.json"


def _table():
    source = json.loads(FIXTURE.read_text(encoding="utf-8"))
    source["view"] = {"search": "", "filters": [], "sort": [], "page": {"index": 0, "size": 50}}
    return source


def test_table_v1_unchanged_by_structural_data_design():
    table = _table()
    before = deepcopy(table)
    validated = validate_snapshot(table)
    assert validated["schema_version"] == "1.0"
    assert validated["source"] == before["source"]
    assert len(select_view(table, scope="all_matching")["rows"]) == len(before["rows"])
    assert table == before


def test_serialized_nested_cell_remains_scalar_text_until_explicit_opt_in():
    table = _table()
    raw = '[{"attribute6":["TEST Failed."]}]'
    table["rows"][0]["values"]["candidate"] = raw
    result = validate_snapshot(table)
    assert result["rows"][0]["values"]["candidate"] == raw
    assert table["rows"][0]["values"]["candidate"] == raw
    for typed_value in ([{"attribute6": ["TEST Failed."]}], {"attribute6": []}):
        changed = deepcopy(table)
        changed["rows"][0]["values"]["candidate"] = typed_value
        with pytest.raises(TableContractError, match="text or null"):
            validate_snapshot(changed)


def test_absent_and_null_coalesce_in_existing_scalar_projection():
    table = _table()
    table["rows"][0]["values"].pop("distance")
    table["rows"][1]["values"]["distance"] = None
    result = select_view(table, scope="all_matching")
    assert result["rows"][0]["values"]["distance"] is None
    assert result["rows"][1]["values"]["distance"] is None
    # HDM must preserve this distinction in its own contract, not assert that
    # table-v1 already supports lossless absent-vs-null structured semantics.


def test_slash_title_is_text_not_a_record_relation():
    table = _table()
    table["columns"][0]["title"] = "project/projects/proj1"
    assert validate_snapshot(table)["columns"][0]["title"] == "project/projects/proj1"
    assert "children" not in validate_snapshot(table)
