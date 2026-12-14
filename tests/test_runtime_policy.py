"""INT-01-03D.1 consumer contract: no external services contacted."""
import json
import os
from pathlib import Path

import pytest

from pah_shared import ExternalPolicyError, external_decision, require_external, runtime_policy_snapshot
from pah_shared.runtime_policy import OPERATIONS, SCHEMA


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch):
    for key in ("PAH_EXTERNAL_POLICY_FILE", "PAH_EXTERNAL_POLICY_REVISION", "PAH_EXTERNAL_POLICY_ALLOW",
                "PAH_HOST_INSTANCE_ID", "PAH_MODULE_INSTANCE_ID", "PAH_LOCAL_ONLY", "PIP_NO_INDEX", "GIT_ALLOW_PROTOCOL"):
        monkeypatch.delenv(key, raising=False)


def write_policy(path, allow, revision):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps({"schema": SCHEMA, "allow_external": allow, "revision": revision}), encoding="utf-8")
    temp.replace(path)


@pytest.fixture
def bound(tmp_path, monkeypatch):
    path = tmp_path / ".pah" / "external_communication.json"
    path.parent.mkdir()
    write_policy(path, True, "a" * 32)
    for key, value in {"PAH_EXTERNAL_POLICY_FILE": str(path), "PAH_EXTERNAL_POLICY_REVISION": "a" * 32,
                       "PAH_EXTERNAL_POLICY_ALLOW": "1", "PAH_HOST_INSTANCE_ID": "host"}.items():
        monkeypatch.setenv(key, value)
    return path


def test_standalone_explicit_owner_permission():
    assert runtime_policy_snapshot()["scope"] == "standalone"
    assert not external_decision("research_service")["permitted"]
    assert require_external("research_service", standalone_allow_external=True)["permitted"]
    with pytest.raises(TypeError):
        runtime_policy_snapshot(standalone_allow_external="yes")


@pytest.mark.parametrize("key", ["PAH_EXTERNAL_POLICY_FILE", "PAH_EXTERNAL_POLICY_REVISION", "PAH_EXTERNAL_POLICY_ALLOW", "PAH_HOST_INSTANCE_ID", "PAH_MODULE_INSTANCE_ID"])
def test_partial_managed_binding_cannot_fall_back(monkeypatch, key):
    monkeypatch.setenv(key, "")
    snap = runtime_policy_snapshot(standalone_allow_external=True)
    assert snap["scope"] == "managed" and not snap["valid"] and not snap["base_external_permitted"]


def test_live_revision_changes(bound):
    assert require_external("application_service")["revision"] == "a" * 32
    write_policy(bound, False, "b" * 32)
    with pytest.raises(ExternalPolicyError) as exc:
        require_external("application_service", standalone_allow_external=True)
    assert exc.value.decision["revision"] == "b" * 32
    assert exc.value.decision["policy_changed_since_launch"]
    write_policy(bound, True, "c" * 32)
    assert require_external("application_service")["revision"] == "c" * 32


@pytest.mark.parametrize("launch_revision", ["a" * 32, "unconfigured", "invalid"])
def test_launch_denial_cannot_be_promoted(bound, monkeypatch, launch_revision):
    monkeypatch.setenv("PAH_EXTERNAL_POLICY_ALLOW", "0")
    monkeypatch.setenv("PAH_EXTERNAL_POLICY_REVISION", launch_revision)
    assert not external_decision("research_service", standalone_allow_external=True)["permitted"]


@pytest.mark.parametrize("key,value", [("PAH_LOCAL_ONLY", "1"), ("PIP_NO_INDEX", "true"), ("PAH_LOCAL_ONLY", "unknown")])
def test_hard_overrides(bound, monkeypatch, key, value):
    monkeypatch.setenv(key, value)
    assert not external_decision("research_service")["permitted"]
    monkeypatch.setenv(key, "false")
    assert external_decision("research_service")["permitted"]


def test_all_operations_and_git_allowlist(bound, monkeypatch):
    for operation, transports in OPERATIONS.items():
        for transport in transports:
            assert require_external(operation, transport=transport)["permitted"]
    monkeypatch.setenv("GIT_ALLOW_PROTOCOL", "file:ssh")
    assert external_decision("git_refresh", transport="ssh")["permitted"]
    assert not external_decision("git_refresh", transport="https")["permitted"]
    monkeypatch.setenv("GIT_ALLOW_PROTOCOL", "")
    assert not external_decision("workspace_git", transport="ssh")["permitted"]
    assert external_decision("research_service")["permitted"]


@pytest.mark.parametrize("operation,transport", [("unknown", None), ("git_refresh", None), ("git_refresh", "file"), ("research_service", "https"), (None, None), ([], None)])
def test_unknown_pairs_deny(bound, operation, transport):
    assert not external_decision(operation, transport=transport)["permitted"]


@pytest.mark.parametrize("raw", ["{}", "null", "not JSON", '{"schema":"pah-external-policy@1","allow_external":true,"allow_external":false,"revision":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"}',
    json.dumps({"schema": SCHEMA, "allow_external": 1, "revision": "a" * 32}),
    json.dumps({"schema": SCHEMA, "allow_external": True, "revision": "unconfigured"}),
    json.dumps({"schema": "other", "allow_external": True, "revision": "a" * 32}),
    json.dumps({"schema": SCHEMA, "allow_external": True, "revision": "a" * 32, "extra": True})])
def test_invalid_policy_fails_closed_without_leaking(bound, raw):
    bound.write_text(raw, encoding="utf-8")
    snap = runtime_policy_snapshot(standalone_allow_external=True)
    assert not snap["valid"] and not snap["base_external_permitted"]
    assert str(bound) not in str(snap)
    assert bound.read_text() == raw


def test_missing_symlink_and_special_file(bound):
    bound.unlink()
    assert not runtime_policy_snapshot()["valid"]
    target = bound.parent / "target"
    write_policy(target, True, "a" * 32)
    try:
        bound.symlink_to(target)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks unavailable")
    assert not runtime_policy_snapshot()["valid"]
    bound.unlink()
    if hasattr(os, "mkfifo"):
        os.mkfifo(bound)
        assert not runtime_policy_snapshot()["valid"]


def test_symlink_metadata_directory(bound, tmp_path):
    moved = tmp_path / "other"
    bound.parent.rename(moved)
    try:
        bound.parent.symlink_to(moved, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("symlinks unavailable")
    assert not runtime_policy_snapshot()["valid"]


def test_relative_or_invalid_binding(bound, monkeypatch):
    monkeypatch.setenv("PAH_EXTERNAL_POLICY_FILE", ".pah/external_communication.json")
    assert not runtime_policy_snapshot()["valid"]
    monkeypatch.setenv("PAH_EXTERNAL_POLICY_FILE", str(bound))
    monkeypatch.setenv("PAH_EXTERNAL_POLICY_ALLOW", "true")
    assert not runtime_policy_snapshot()["valid"]
    monkeypatch.setenv("PAH_EXTERNAL_POLICY_ALLOW", "1")
    monkeypatch.setenv("PAH_EXTERNAL_POLICY_REVISION", "invalid")
    assert not runtime_policy_snapshot()["valid"]


def test_unreadable_policy(bound, monkeypatch):
    def refuse(*args, **kwargs):
        raise PermissionError("private path or detail")
    monkeypatch.setattr(os, "open", refuse)
    snap = runtime_policy_snapshot()
    assert not snap["valid"] and "private path" not in str(snap)
