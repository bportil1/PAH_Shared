"""Offline scientific snapshot parity acceptance tests."""
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from p5_20_numerical_parity import inspect_manifest, main


def make_case(tmp_path, before, after, *, module="hsqa_dbn", atol=0.0, rtol=0.0):
    a = json.dumps(before, allow_nan=False).encode()
    b = json.dumps(after, allow_nan=False).encode()
    (tmp_path / "reference.json").write_bytes(a)
    (tmp_path / "candidate.json").write_bytes(b)
    return {"schema": "pah.p5-20-parity-manifest@1", "comparisons": [{
        "id": "fixture", "module": module, "root": str(tmp_path),
        "reference": "reference.json", "candidate": "candidate.json",
        "reference_sha256": hashlib.sha256(a).hexdigest(), "atol": atol, "rtol": rtol}]}


def test_exact_parity_and_provenance(tmp_path):
    report = inspect_manifest(make_case(tmp_path, {"loss": [1.0, 2.0], "phase": "train"}, {"loss": [1, 2], "phase": "train"}))
    assert report["status"] == "SNAPSHOT_PARITY_PASS_LIVE_UNVERIFIED"
    assert report["comparisons"][0]["numeric_values"] == 2
    assert report["legacy_retirement_authorized"] is False


def test_tolerance_and_failure(tmp_path):
    m = make_case(tmp_path, {"mi": [0.1, 0.2]}, {"mi": [0.101, 0.2]}, atol=0.002)
    assert inspect_manifest(m)["comparisons"][0]["status"] == "SNAPSHOT_PARITY_PASS"
    m["comparisons"][0]["atol"] = 0.0001
    assert inspect_manifest(m)["status"] == "FAIL"


def test_structure_and_boolean_not_numeric(tmp_path):
    for a, b in [({"x": [1]}, {"x": [1, 2]}), ({"x": 1}, {"x": True}), ({"x": 1}, {"y": 1})]:
        assert inspect_manifest(make_case(tmp_path, a, b, atol=999))["status"] == "FAIL"


def test_reference_tampering(tmp_path):
    m = make_case(tmp_path, [1], [1])
    (tmp_path / "reference.json").write_text("[2]")
    assert "SHA-256" in inspect_manifest(m)["comparisons"][0]["issues"][0]


def test_reject_symlink_and_traversal(tmp_path):
    m = make_case(tmp_path, [1], [1])
    m["comparisons"][0]["candidate"] = "../candidate.json"
    assert inspect_manifest(m)["status"] == "FAIL"
    (tmp_path / "link.json").symlink_to(tmp_path / "candidate.json")
    m["comparisons"][0]["candidate"] = "link.json"
    assert inspect_manifest(m)["status"] == "FAIL"


def test_nonfinite_and_same_file(tmp_path):
    m = make_case(tmp_path, [1], [1])
    m["comparisons"][0]["candidate"] = "reference.json"
    assert inspect_manifest(m)["status"] == "FAIL"
    m["comparisons"][0]["candidate"] = "candidate.json"
    (tmp_path / "candidate.json").write_text("[NaN]")
    assert inspect_manifest(m)["status"] == "FAIL"


def test_bad_tolerances_and_duplicate_ids(tmp_path):
    m = make_case(tmp_path, [1], [1])
    m["comparisons"][0]["rtol"] = -1
    assert inspect_manifest(m)["status"] == "FAIL"
    m["comparisons"][0]["rtol"] = 0
    m["comparisons"].append(dict(m["comparisons"][0]))
    assert inspect_manifest(m)["status"] == "FAIL"


def test_cli_exit_status(tmp_path):
    m = make_case(tmp_path, [1], [2])
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(m))
    assert main(["--manifest", str(path)]) == 1
    m["comparisons"][0]["atol"] = 1
    path.write_text(json.dumps(m))
    assert main(["--manifest", str(path)]) == 0
