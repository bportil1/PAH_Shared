#!/usr/bin/env python3
"""Read-only, explicit-manifest storage boundary verification for P5-20.

The manifest identifies local projects and files; never crawls other files,
opens a database connection, changes contents, or contacts external services.
This is an evidence check, not proof of application authorization or parity.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import stat

SCHEMA = "pah.p5-20-storage-manifest@1"
OWNERS = {"pah", "pypique", "hsqa", "ml_lab", "code_analyzer"}
MAX_HASH_BYTES = 128 * 1024 * 1024
SQLITE_MAGIC = b"SQLite format 3\x00"


def _relative_path(value):
    if not isinstance(value, str) or not value or "\\" in value or "\x00" in value:
        raise ValueError("invalid relative path")
    path = PurePosixPath(value)
    if path.is_absolute() or any(part in {".", ".."} for part in value.split("/")) or path.parts[0] == "":
        raise ValueError("path must be project-relative and cannot traverse directories")
    return path


def _checked_file(root: Path, relative: str):
    """No symlink components, no path escapes; advisory scan only (not race-proof)."""
    rel = _relative_path(relative)
    current = root
    for part in rel.parts:
        current = current / part
        mode = current.lstat().st_mode
        if stat.S_ISLNK(mode):
            raise ValueError("symlink component prohibited")
    if not stat.S_ISREG(current.lstat().st_mode):
        raise ValueError("not a regular file")
    resolved = current.resolve(strict=True)
    if not resolved.is_relative_to(root):
        raise ValueError("file escapes project root")
    return resolved


def _digest(file: Path, *, limit: int):
    if file.stat().st_size > limit:
        raise ValueError("artifact exceeds hash limit")
    digest = hashlib.sha256()
    with file.open("rb") as handle:
        while True:
            block = handle.read(1024 * 1024)
            if not block:
                break
            digest.update(block)
    return digest.hexdigest()


def inspect_manifest(manifest: dict) -> dict:
    result = {"schema": "pah.p5-20-storage-audit@1", "status": "FAIL",
              "projects": [], "issues": [], "scientific_parity": "UNVERIFIED",
              "hosted_isolation": "UNVERIFIED", "legacy_retirement_authorized": False,
              "limitations": "Advisory snapshot; no live authorization, race protection, or SQLite query validation"}
    if not isinstance(manifest, dict) or manifest.get("schema") != SCHEMA or not isinstance(manifest.get("projects"), list) or len(manifest["projects"]) < 2:
        result["issues"].append("invalid schema or fewer than two project declarations")
        return result
    roots_seen = set()
    files_seen = {}
    owners_by_file = {}
    ids_seen = set()
    for index, project in enumerate(manifest["projects"]):
        entry = {"id": None, "stores_checked": 0, "artifacts_checked": 0, "issues": []}
        result["projects"].append(entry)
        if not isinstance(project, dict):
            entry["issues"].append("invalid project declaration")
            continue
        ident = project.get("id")
        entry["id"] = ident
        if not isinstance(ident, str) or not ident.strip() or ident in ids_seen:
            entry["issues"].append("missing or repeated project ID")
        else:
            ids_seen.add(ident)
        root_text = project.get("root")
        if not isinstance(root_text, str):
            entry["issues"].append("missing root")
            continue
        supplied = Path(root_text)
        if not supplied.is_absolute() or supplied.is_symlink() or not supplied.is_dir():
            entry["issues"].append("root must be an existing absolute nonsymlink directory")
            continue
        root = supplied.resolve()
        if str(root) in roots_seen:
            entry["issues"].append("project root reused")
        roots_seen.add(str(root))
        for kind, key in (("sqlite", "stores"), ("artifact", "artifacts")):
            records = project.get(key, [])
            if not isinstance(records, list):
                entry["issues"].append(key + " must be a list")
                continue
            for position, record in enumerate(records):
                label = f"{key}[{position}]"
                try:
                    if not isinstance(record, dict):
                        raise ValueError("entry must be an object")
                    owner = record.get("owner")
                    if owner not in OWNERS:
                        raise ValueError("unknown owning module")
                    path = record.get("path")
                    file = _checked_file(root, path)
                    metadata = file.stat()
                    identity = (metadata.st_dev, metadata.st_ino)
                    previous = files_seen.setdefault(identity, (ident, owner, path))
                    if previous != (ident, owner, path):
                        raise ValueError("same physical file claimed by multiple entries/projects")
                    owner_key = (ident, path)
                    previous_owner = owners_by_file.setdefault(owner_key, owner)
                    if previous_owner != owner:
                        raise ValueError("one path claimed by multiple module owners")
                    if kind == "sqlite":
                        if not str(path).endswith((".sqlite", ".sqlite3", ".db")):
                            raise ValueError("store path is not a declared SQLite extension")
                        with file.open("rb") as handle:
                            if handle.read(16) != SQLITE_MAGIC:
                                raise ValueError("SQLite header invalid")
                        entry["stores_checked"] += 1
                    else:
                        sha = record.get("sha256")
                        if not isinstance(sha, str) or len(sha) != 64 or any(c not in "0123456789abcdef" for c in sha):
                            raise ValueError("artifact requires lowercase 64-character sha256")
                        if _digest(file, limit=MAX_HASH_BYTES) != sha:
                            raise ValueError("artifact digest mismatch")
                        entry["artifacts_checked"] += 1
                except (OSError, ValueError, TypeError) as exc:
                    entry["issues"].append(f"{label}: {exc}")
    if any(not (project.get("stores_checked") or project.get("artifacts_checked")) for project in result["projects"]):
        result["issues"].append("each project must have at least one checked storage item")
    resolved_roots = [Path(p["root"]).resolve() for p in manifest["projects"]
                      if isinstance(p, dict) and isinstance(p.get("root"), str)
                      and Path(p["root"]).is_dir()]
    for i, first in enumerate(resolved_roots):
        for second in resolved_roots[i + 1:]:
            if first.is_relative_to(second) or second.is_relative_to(first):
                result["issues"].append("project roots overlap")
    if not any(p["issues"] for p in result["projects"]) and not result["issues"]:
        result["status"] = "STATIC_BOUNDARIES_PASS_HOSTED_UNVERIFIED"
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args(argv)
    try:
        result = inspect_manifest(json.loads(args.manifest.read_text(encoding="utf-8")))
    except (OSError, ValueError, UnicodeError) as exc:
        result = {"schema": "pah.p5-20-storage-audit@1", "status": "FAIL", "issues": [str(exc)],
                  "legacy_retirement_authorized": False}
    output = json.dumps(result, indent=2, sort_keys=True)
    print(output)
    if args.report:
        args.report.write_text(output + "\n", encoding="utf-8")
    return 0 if result["status"] == "STATIC_BOUNDARIES_PASS_HOSTED_UNVERIFIED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
