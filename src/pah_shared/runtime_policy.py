"""Read-only consumer contract for PAH's host external communication policy.

No host import, network request, policy write or process-global configuration.
Call require_external immediately before each external request/transfer; a
permission is not a reusable token or a network sandbox.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import stat

SCHEMA = "pah-external-policy@1"
RUNTIME_POLICY_CONTRACT_VERSION = 1
OPERATIONS = {
    "git_acquisition": ("ssh", "https"),
    "git_refresh": ("ssh", "https"),
    "workspace_git": ("ssh", "https"),
    "dependency_download": (None,),
    "browser_asset_download": (None,),
    "system_tool_download": (None,),
    "research_service": (None,),
    "application_service": (None,),
}
_BINDING = ("PAH_EXTERNAL_POLICY_FILE", "PAH_EXTERNAL_POLICY_REVISION",
            "PAH_EXTERNAL_POLICY_ALLOW")
_MANAGED_MARKERS = ("PAH_HOST_INSTANCE_ID", "PAH_MODULE_INSTANCE_ID")
_OFFLINE = ("PAH_LOCAL_ONLY", "PIP_NO_INDEX")


class ExternalPolicyError(PermissionError):
    """A requested external operation is not permitted by the runtime contract."""

    def __init__(self, decision: dict):
        self.decision = decision
        super().__init__(" ".join(decision["blockers"]))


def _revision(value: object) -> bool:
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{32}", value) is not None


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate policy field")
        result[key] = value
    return result


def _read_policy(path: Path) -> dict:
    # The host uses a real .pah directory and an atomically replaced regular
    # file. Refuse symlinks and special files rather than blocking on a FIFO.
    if not path.is_absolute() or path.name != "external_communication.json" or path.parent.name != ".pah":
        raise ValueError("Invalid policy binding")
    if not stat.S_ISDIR(path.parent.lstat().st_mode):
        raise ValueError("Invalid policy directory")
    before = path.lstat()
    if not stat.S_ISREG(before.st_mode):
        raise ValueError("Invalid policy file")
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    fd = os.open(path, flags)
    try:
        opened = os.fstat(fd)
        if not stat.S_ISREG(opened.st_mode):
            raise ValueError("Invalid policy file")
        # If the platform cannot reject symlinks atomically, still refuse a
        # different inode. A concurrent host replace can safely deny one call.
        if (before.st_dev, before.st_ino) != (opened.st_dev, opened.st_ino):
            raise ValueError("Policy changed during open")
        with os.fdopen(fd, "r", encoding="utf-8", closefd=False) as stream:
            raw = json.load(stream, object_pairs_hook=_unique)
    finally:
        os.close(fd)
    if (not isinstance(raw, dict) or set(raw) != {"schema", "allow_external", "revision"}
            or raw["schema"] != SCHEMA or type(raw["allow_external"]) is not bool
            or not _revision(raw["revision"])):
        raise ValueError("Invalid policy format")
    return raw


def runtime_policy_snapshot(*, standalone_allow_external: bool = False) -> dict:
    """Observe live host policy and inherited restrictions without writing.

    Any binding field or managed-instance marker implies managed mode, even
    when empty/incomplete. Standalone permission is an explicit owner decision
    (default deny), ignored in managed mode. A launch denial is sticky until
    restart: 03D deliberately supplies offline flags to isolated processes.
    """
    if type(standalone_allow_external) is not bool:
        raise TypeError("standalone_allow_external must be a boolean")
    env = os.environ.copy()
    managed = any(key in env for key in (*_BINDING, *_MANAGED_MARKERS))
    overrides = [key for key in _OFFLINE
                 if env.get(key, "").strip().lower() not in ("", "0", "false", "no", "off")]
    blockers = []
    launch_revision = current_revision = configured = launch_allowed = None
    valid = True
    if managed:
        launch_revision = env.get(_BINDING[1])
        launch_value = env.get(_BINDING[2])
        valid_binding = (bool(env.get(_BINDING[0])) and
                         (_revision(launch_revision) or launch_revision in ("unconfigured", "invalid")) and
                         launch_value in ("0", "1") and
                         (launch_value == "0" or _revision(launch_revision)))
        # Do not expose malformed input, paths, or arbitrary environment text.
        if not (_revision(launch_revision) or launch_revision in ("unconfigured", "invalid")):
            launch_revision = None
        if launch_value in ("0", "1"):
            launch_allowed = launch_value == "1"
        if not valid_binding:
            valid = False
            blockers.append("Managed runtime policy binding is missing or invalid.")
        else:
            try:
                raw = _read_policy(Path(env[_BINDING[0]]))
                configured = raw["allow_external"]
                current_revision = raw["revision"]
            except (OSError, ValueError, RuntimeError):
                valid = False
                blockers.append("Host external communication policy is missing, unreadable or invalid.")
            if configured is False:
                blockers.append("Host external communication is disabled.")
        if launch_allowed is not True:
            blockers.append("Managed runtime was launched without external permission; restart required to reconsider.")
    elif not standalone_allow_external:
        blockers.append("Standalone owner has not explicitly permitted external communication.")
    blockers.extend(f"{key} enforces local-only mode." for key in overrides)
    changed = managed and (not valid or launch_revision != current_revision)
    return {
        "schema": SCHEMA, "contract_version": RUNTIME_POLICY_CONTRACT_VERSION,
        "scope": "managed" if managed else "standalone", "valid": valid,
        "configured_allow_external": configured, "launch_external_permitted": launch_allowed,
        "launch_revision": launch_revision, "revision": current_revision,
        "policy_changed_since_launch": changed,
        "base_external_permitted": not blockers, "hard_offline_overrides": overrides,
        "git_transport_restriction_present": "GIT_ALLOW_PROTOCOL" in env,
        "git_protocols": tuple(p for p in ("ssh", "https") if p in env["GIT_ALLOW_PROTOCOL"].split(":"))
                         if "GIT_ALLOW_PROTOCOL" in env else None,
        "blockers": blockers,
        "execution_authorized": False,
    }


def external_decision(operation: str, *, transport: str | None = None,
                      standalone_allow_external: bool = False) -> dict:
    """Re-observe policy at each call; unknown operations/transports deny."""
    snapshot = runtime_policy_snapshot(standalone_allow_external=standalone_allow_external)
    blockers = list(snapshot["blockers"])
    known = isinstance(operation, str) and operation in OPERATIONS
    if not known or (transport is not None and not isinstance(transport, str)) or transport not in OPERATIONS[operation]:
        blockers.append("Unknown external operation or unsupported transport.")
    elif transport is not None and snapshot["git_protocols"] is not None and transport not in snapshot["git_protocols"]:
        blockers.append("Git transport prohibited by GIT_ALLOW_PROTOCOL.")
    return {"operation": operation if known else None,
            "transport": transport if isinstance(transport, str) and transport in ("ssh", "https") else None,
            "scope": snapshot["scope"], "permitted": not blockers, "blockers": blockers,
            "revision": snapshot["revision"], "policy_changed_since_launch": snapshot["policy_changed_since_launch"]}


def require_external(operation: str, *, transport: str | None = None,
                     standalone_allow_external: bool = False) -> dict:
    """Raise ExternalPolicyError before a blocked external operation."""
    decision = external_decision(operation, transport=transport,
                                 standalone_allow_external=standalone_allow_external)
    if not decision["permitted"]:
        raise ExternalPolicyError(decision)
    return decision
