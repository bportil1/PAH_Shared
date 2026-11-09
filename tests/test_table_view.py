"""Pure-stdlib table contract tests: no host, Flask, Dash or ML installs."""
import json
from copy import deepcopy
from importlib.resources import as_file
from pathlib import Path

import pytest

from pah_shared import TableContractError, select_view, static_asset, validate_snapshot

FIXTURE = Path(__file__).parent / "fixtures" / "table-view-v1.json"


@pytest.fixture
def snapshot():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def test_filter_sort_current_page(snapshot):
    result = select_view(snapshot)
    assert [r["id"] for r in result["rows"]] == ["r2", "r4"]
    assert [c["id"] for c in result["columns"]] == ["candidate", "distance", "samples"]
    assert result["total_filtered_rows"] == 3
    assert "internal" not in result["rows"][0]["values"]


def test_all_matching_includes_every_page_in_order(snapshot):
    view = select_view(snapshot, scope="all_matching")
    assert [r["id"] for r in view["rows"]] == ["r2", "r4", "r3"]
    assert view["rows"][-1]["values"]["distance"] is None


def test_no_mutation(snapshot):
    original = deepcopy(snapshot)
    validate_snapshot(snapshot)
    select_view(snapshot)
    assert snapshot == original


def test_hidden_columns_do_not_enter_search(snapshot):
    snapshot["view"]["filters"] = []
    snapshot["view"]["search"] = "secret"
    assert select_view(snapshot, scope="all_matching")["rows"] == []


def test_filter_on_hidden_column_is_allowed(snapshot):
    snapshot["view"]["filters"] = [{"column_id": "internal", "op": "eq", "value": "secret-a"}]
    rows = select_view(snapshot, scope="all_matching")["rows"]
    assert [r["id"] for r in rows] == ["r1"]
    assert "internal" not in rows[0]["values"]


def test_duplicate_ids_fail(snapshot):
    snapshot["rows"].append(deepcopy(snapshot["rows"][0]))
    with pytest.raises(TableContractError, match="Duplicate row"):
        select_view(snapshot)


def test_unknown_column_fails(snapshot):
    snapshot["rows"][0]["values"]["does_not_exist"] = "invalid"
    with pytest.raises(TableContractError, match="Unknown value"):
        select_view(snapshot)


def test_invalid_numeric_and_type_fail(snapshot):
    snapshot["rows"][0]["values"]["distance"] = float("nan")
    with pytest.raises(TableContractError):
        select_view(snapshot)
    snapshot["rows"][0]["values"]["distance"] = "0.15"
    with pytest.raises(TableContractError):
        select_view(snapshot)


def test_unsafe_large_integer_fails(snapshot):
    snapshot["rows"][0]["values"]["samples"] = 2**53
    with pytest.raises(TableContractError):
        select_view(snapshot)


def test_window_cannot_claim_all_matching(snapshot):
    snapshot["data_scope"] = "window"
    snapshot["rows"] = snapshot["rows"][:2]
    snapshot["window"] = {"offset": 0, "total_filtered_rows": 101}
    assert select_view(snapshot)["total_filtered_rows"] == 101
    with pytest.raises(TableContractError, match="query the owner"):
        select_view(snapshot, scope="all_matching")


def test_window_offset_and_bounds_are_checked(snapshot):
    snapshot["data_scope"] = "window"
    snapshot["rows"] = snapshot["rows"][:2]
    snapshot["window"] = {"offset": 2, "total_filtered_rows": 101}
    with pytest.raises(TableContractError, match="Window metadata"):
        validate_snapshot(snapshot)


def test_nulls_last_both_sort_directions(snapshot):
    snapshot["view"]["filters"] = []
    snapshot["view"]["sort"][0]["direction"] = "desc"
    assert [r["id"] for r in select_view(snapshot, scope="all_matching")["rows"]] == ["r1", "r4", "r2", "r3"]


def test_missing_values_are_null(snapshot):
    del snapshot["rows"][0]["values"]["distance"]
    row = next(r for r in select_view(snapshot, scope="all_matching")["rows"] if r["id"] == "r1") if not snapshot["view"]["filters"] else None
    snapshot["view"]["filters"] = []
    row = next(r for r in select_view(snapshot, scope="all_matching")["rows"] if r["id"] == "r1")
    assert row["values"]["distance"] is None


def test_page_size_and_index_rejected(snapshot):
    snapshot["view"]["page"] = {"index": -1, "size": 1001}
    with pytest.raises(TableContractError):
        validate_snapshot(snapshot)


def test_bundled_offline_assets():
    for name in ("table_view.mjs", "table.css"):
        with as_file(static_asset(name)) as path:
            assert path.is_file() and path.stat().st_size > 100
    with pytest.raises(ValueError):
        static_asset("../../secrets.txt")
