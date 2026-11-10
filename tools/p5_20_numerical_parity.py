#!/usr/bin/env python3
"""Offline, read-only comparison of explicitly supplied scientific JSON snapshots.

This checks recorded outputs, not reproducibility or parity of live model execution.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path, PurePosixPath
import stat

SCHEMA = "pah.p5-20-parity-manifest@1"
REPORT_SCHEMA = "pah.p5-20-parity-report@1"
MODULES = {"hsqa_dbn", "pypique", "ml_lab"}
MAX_FILE_BYTES = 16 * 1024 * 1024
MAX_VALUES = 500_000
MAX_DEPTH = 64


def _nonfinite(value):
    raise ValueError("nonfinite JSON number: " + value)


def _digest_and_load(root: Path, relative: str):
    if not isinstance(relative, str) or not relative or "\\" in relative or "\x00" in relative:
        raise ValueError("invalid relative file path")
    segments = relative.split("/")
    if any(s in ("", ".", "..") for s in segments) or PurePosixPath(relative).is_absolute():
        raise ValueError("snapshot must be project-relative without traversal")
    current = root
    for segment in segments:
        current = current / segment
        mode = current.lstat().st_mode
        if stat.S_ISLNK(mode):
            raise ValueError("symlink path prohibited")
    if not stat.S_ISREG(current.lstat().st_mode):
        raise ValueError("snapshot is not a regular file")
    if not current.resolve(strict=True).is_relative_to(root):
        raise ValueError("snapshot escaped declared root")
    if current.stat().st_size > MAX_FILE_BYTES:
        raise ValueError("snapshot exceeds size limit")
    data = current.read_bytes()
    if len(data) > MAX_FILE_BYTES:
        raise ValueError("snapshot exceeds size limit")
    digest = hashlib.sha256(data).hexdigest()
    return json.loads(data.decode("utf-8"), parse_constant=_nonfinite), digest, (current.stat().st_dev, current.stat().st_ino)


def _valid_digest(value):
    return isinstance(value, str) and len(value) == 64 and all(c in "0123456789abcdef" for c in value)


def _tolerance(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
        raise ValueError(name + " must be a finite nonnegative number")
    return float(value)


def _compare(reference, candidate, atol, rtol):
    metrics = {"values_checked": 0, "numeric_values": 0, "max_abs_error": 0.0, "max_rel_error": 0.0}
    failures = []
    stack = [(reference, candidate, "$", 0)]
    while stack:
        a, b, path, depth = stack.pop()
        metrics["values_checked"] += 1
        if metrics["values_checked"] > MAX_VALUES or depth > MAX_DEPTH:
            raise ValueError("snapshot shape exceeds comparison limits")
        if isinstance(a, dict) and isinstance(b, dict):
            if a.keys() != b.keys():
                failures.append(path + ": JSON object keys differ")
                break
            for key in reversed(sorted(a)):
                stack.append((a[key], b[key], path + "[" + json.dumps(key) + "]", depth + 1))
        elif isinstance(a, list) and isinstance(b, list):
            if len(a) != len(b):
                failures.append(path + ": sequence lengths differ")
                break
            for idx in range(len(a) - 1, -1, -1):
                stack.append((a[idx], b[idx], path + f"[{idx}]", depth + 1))
        elif (isinstance(a, (int, float)) and not isinstance(a, bool) and
              isinstance(b, (int, float)) and not isinstance(b, bool)):
            if not math.isfinite(a) or not math.isfinite(b):
                raise ValueError("nonfinite numerical input")
            metrics["numeric_values"] += 1
            delta = abs(a - b)
            rel = delta / max(abs(a), abs(b)) if a or b else 0.0
            metrics["max_abs_error"] = max(metrics["max_abs_error"], delta)
            metrics["max_rel_error"] = max(metrics["max_rel_error"], rel)
            if delta > atol + rtol * abs(a):
                failures.append(path + ": exceeds tolerance")
                if len(failures) == 10:
                    break
        elif type(a) is not type(b) or a != b:
            failures.append(path + ": nonnumerical values/types differ")
            if len(failures) == 10:
                break
    return metrics, failures


def inspect_manifest(manifest: dict) -> dict:
    report = {"schema": REPORT_SCHEMA, "status": "FAIL", "comparisons": [], "issues": [],
              "live_scientific_parity": "UNVERIFIED", "hosted_browser": "UNVERIFIED",
              "legacy_retirement_authorized": False}
    if not isinstance(manifest, dict) or manifest.get("schema") != SCHEMA or not isinstance(manifest.get("comparisons"), list) or not manifest["comparisons"]:
        report["issues"].append("invalid manifest schema or empty comparisons")
        return report
    seen = set()
    for idx, spec in enumerate(manifest["comparisons"]):
        entry = {"index": idx, "status": "FAIL", "issues": []}
        report["comparisons"].append(entry)
        try:
            if not isinstance(spec, dict):
                raise ValueError("comparison must be an object")
            module = spec.get("module")
            name = spec.get("id")
            entry.update({"module": module, "id": name})
            if module not in MODULES or not isinstance(name, str) or not name.strip() or (module, name) in seen:
                raise ValueError("invalid module, comparison id, or duplicate comparison")
            seen.add((module, name))
            root_raw = spec.get("root")
            if not isinstance(root_raw, str) or not Path(root_raw).is_absolute() or Path(root_raw).is_symlink() or not Path(root_raw).is_dir():
                raise ValueError("root must be an absolute existing nonsymlink directory")
            root = Path(root_raw).resolve(strict=True)
            atol = _tolerance(spec.get("atol"), "atol")
            rtol = _tolerance(spec.get("rtol"), "rtol")
            if not _valid_digest(spec.get("reference_sha256")):
                raise ValueError("reference_sha256 is required")
            a, hash_a, identity_a = _digest_and_load(root, spec.get("reference"))
            b, hash_b, identity_b = _digest_and_load(root, spec.get("candidate"))
            if identity_a == identity_b:
                raise ValueError("reference and candidate resolve to the same file")
            if hash_a != spec["reference_sha256"]:
                raise ValueError("reference SHA-256 mismatch")
            if "candidate_sha256" in spec and (not _valid_digest(spec["candidate_sha256"]) or hash_b != spec["candidate_sha256"]):
                raise ValueError("candidate SHA-256 mismatch")
            entry.update({"reference_sha256": hash_a, "candidate_sha256": hash_b, "atol": atol, "rtol": rtol})
            metrics, failures = _compare(a, b, atol, rtol)
            entry.update(metrics)
            entry["issues"].extend(failures)
            if not failures:
                entry["status"] = "SNAPSHOT_PARITY_PASS"
        except (OSError, ValueError, TypeError, OverflowError, UnicodeError) as exc:
            entry["issues"].append(str(exc))
    if all(e["status"] == "SNAPSHOT_PARITY_PASS" for e in report["comparisons"]):
        report["status"] = "SNAPSHOT_PARITY_PASS_LIVE_UNVERIFIED"
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args(argv)
    try:
        report = inspect_manifest(json.loads(args.manifest.read_text(encoding="utf-8"), parse_constant=_nonfinite))
    except (OSError, ValueError, UnicodeError) as exc:
        report = {"schema": REPORT_SCHEMA, "status": "FAIL", "issues": [str(exc)],
                  "live_scientific_parity": "UNVERIFIED", "legacy_retirement_authorized": False}
    output = json.dumps(report, indent=2, sort_keys=True, allow_nan=False)
    print(output)
    if args.report:
        args.report.write_text(output + "\n", encoding="utf-8")
    return 0 if report["status"] == "SNAPSHOT_PARITY_PASS_LIVE_UNVERIFIED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
