#!/usr/bin/env python3
"""Offline, opt-in six-checkout integration readiness; no source edits.

Static contract presence is NOT execution/hosted acceptance. Optional tests run
only with --run-tests; subprocesses are local and inherit offline env flags.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import importlib.util

# Files are *minimum checkpoint evidence*, not proof of functional correctness.
CHECKPOINTS = {
    "pah": (
        "tests/test_p5_18_cross_module_acceptance.py",
        "tests/test_p5_18_workspace_source_evidence.py",
    ),
    "pypique": (
        "tests/test_p5_17_shared_concluded_graph.py",
        "docs/PAH_P5_18_PYPIQUE_SOURCE_EVIDENCE_PROJECTION.md",
    ),
    "hsqa": ("tests/test_p5_17_shared_plot_pilot.py",),
    "ml_lab": (
        "tests/test_xml_catalog_acceptance_p516.py",
        "tests/test_xml_shared_hierarchy_p517.py",
    ),
    "code_analyzer": (
        "tests/test_p519_source_change_acceptance.py",
        "tests/test_p518_source_evidence_navigation.py",
    ),
    "shared": (
        "tests/test_p5_17_contract_acceptance.mjs",
        "tests/test_plot_adapter.mjs",
        "tests/test_graph_adapter.mjs",
        "tests/test_hierarchy_adapter.mjs",
    ),
}

# Run only scoped, directly relevant tests. Full-suite/hosted tests remain separate.
TESTS = {
    "pah": ("python", "-m", "pytest", "-q", "tests/test_p5_18_cross_module_acceptance.py"),
    "pypique": ("python", "-m", "pytest", "-q", "tests/test_p5_17_shared_concluded_graph.py"),
    "hsqa": ("python", "-m", "pytest", "-q", "tests/test_p5_17_shared_plot_pilot.py"),
    "ml_lab": ("python", "-m", "pytest", "-q", "tests/test_xml_catalog_acceptance_p516.py", "tests/test_xml_shared_hierarchy_p517.py"),
    "code_analyzer": ("python", "-m", "pytest", "-q", "tests/test_p519_source_change_acceptance.py", "tests/test_p518_source_evidence_navigation.py"),
    "shared": ("node", "--test", "tests/test_p5_17_contract_acceptance.mjs", "tests/test_plot_adapter.mjs", "tests/test_graph_adapter.mjs", "tests/test_hierarchy_adapter.mjs"),
}


def inspect(roots: dict[str, Path], *, run_tests: bool = False,
            python: str = sys.executable) -> dict:
    result = {"schema": "pah.p5-20-readiness@1", "repositories": {},
              "hosted_browser": "UNVERIFIED", "scientific_numeric_parity": "UNVERIFIED",
              "legacy_retirement_authorized": False}
    for name in CHECKPOINTS:
        supplied_root = roots[name]
        root = supplied_root.resolve()
        entry = {"root": str(root), "missing": [], "checkpoint": "UNVERIFIED",
                 "tests": "NOT_RUN"}
        # Reject absent repositories and symlinked checkpoint files. These files
        # are inspected only for presence, not executed unless explicitly requested.
        if not root.is_dir() or supplied_root.is_symlink():
            entry["missing"] = ["repository root unavailable or symlinked"]
        else:
            for rel in CHECKPOINTS[name]:
                target = root / rel
                if not target.is_file() or target.is_symlink():
                    entry["missing"].append(rel)
        if not entry["missing"]:
            entry["checkpoint"] = "PRESENT_NOT_VERIFIED"
            if run_tests:
                cmd = list(TESTS[name]); cmd[0] = python if cmd[0] == "python" else cmd[0]
                env = os.environ.copy()
                env.update({"PIP_NO_INDEX": "1", "PIP_DISABLE_PIP_VERSION_CHECK": "1"})
                env["PYTHONPATH"] = os.pathsep.join([str(root / "src"), str(root), env.get("PYTHONPATH", "")])
                try:
                    finished = subprocess.run(cmd, cwd=root, env=env,
                                              capture_output=True, text=True,
                                              timeout=120, check=False)
                    entry["tests"] = "PASS" if finished.returncode == 0 else "FAIL"
                    entry["exit_code"] = finished.returncode
                    entry["output_tail"] = (finished.stdout + finished.stderr)[-2000:]
                except (OSError, subprocess.TimeoutExpired) as exc:
                    entry["tests"] = "UNVERIFIED"
                    entry["error"] = str(exc)[:400]
        result["repositories"][name] = entry
    result["readiness"] = ("OFFLINE_CHECKS_PASS_HOSTED_UNVERIFIED"
                           if run_tests and all(x["tests"] == "PASS" for x in result["repositories"].values())
                           else "INCOMPLETE_OR_UNVERIFIED")
    return result


def inspect_storage_manifest(path: Path) -> dict:
    """Load optional explicit storage evidence without guessing any project paths."""
    module_path = Path(__file__).with_name("p5_20_storage_boundaries.py")
    spec = importlib.util.spec_from_file_location("p520_storage", module_path)
    if spec is None or spec.loader is None:
        return {"status": "FAIL", "issues": ["storage auditor unavailable"]}
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    try:
        return module.inspect_manifest(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, UnicodeError, ValueError) as exc:
        return {"status": "FAIL", "issues": [str(exc)]}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    for name in CHECKPOINTS:
        p.add_argument("--" + name.replace("_", "-"), type=Path, required=True)
    p.add_argument("--storage-manifest", type=Path, help="Explicit local project storage manifest (read-only audit)")
    p.add_argument("--run-tests", action="store_true", help="Execute selected local regressions; never installs dependencies")
    p.add_argument("--python", default=sys.executable)
    p.add_argument("--report", type=Path, help="Optional JSON report destination (runner only; repo files unchanged)")
    args = p.parse_args(argv)
    roots = {name: getattr(args, name) for name in CHECKPOINTS}
    report = inspect(roots, run_tests=args.run_tests, python=args.python)
    report["storage_boundaries"] = inspect_storage_manifest(args.storage_manifest) if args.storage_manifest else {"status": "UNVERIFIED"}
    output = json.dumps(report, indent=2, sort_keys=True)
    print(output)
    if args.report:
        args.report.write_text(output + "\n", encoding="utf-8")
    return 0 if (all(not r["missing"] for r in report["repositories"].values())
                 and (not args.run_tests or all(r["tests"] == "PASS" for r in report["repositories"].values()))
                 and report["storage_boundaries"]["status"] != "FAIL") else 1


if __name__ == "__main__":
    raise SystemExit(main())
