#!/usr/bin/env python3
"""Offline P5-17 producer/consumer contract acceptance runner.

Requires explicit checkout paths; never downloads or updates dependencies.
This runs contract tests, not real hosted browser, visual, or numerical parity.
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import subprocess
import sys

PRODUCERS = {
    "hsqa": "tests/test_p5_17_shared_plot_pilot.py",
    "pypique": "tests/test_p5_17_shared_concluded_graph.py",
    "code_analyzer": "tests/test_p5_17_shared_call_graph_pilot.py",
    "ml_lab": "tests/test_xml_shared_hierarchy_p517.py",
}
SHARED = [
    "tests/test_plot_adapter.mjs", "tests/test_graph_adapter.mjs",
    "tests/test_hierarchy_adapter.mjs", "tests/test_p5_17_contract_acceptance.mjs",
]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--shared", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--hsqa", type=Path, required=True)
    parser.add_argument("--pypique", type=Path, required=True)
    parser.add_argument("--code-analyzer", type=Path, required=True, dest="code_analyzer")
    parser.add_argument("--ml-lab", type=Path, required=True, dest="ml_lab")
    parser.add_argument("--python", default=sys.executable, help="Python with producer test dependencies installed")
    args = parser.parse_args(argv)
    roots = {"shared": args.shared, **{name: getattr(args, name) for name in PRODUCERS}}
    for name, root in roots.items():
        expected = SHARED if name == "shared" else [PRODUCERS[name]]
        for relative in expected:
            if not (root / relative).is_file():
                print(f"NOT RUN {name}: missing {root / relative}", file=sys.stderr)
                return 2
    commands = [("shared", ["node", "--test", *SHARED])]
    commands.extend((name, [args.python, "-m", "pytest", "-q", relative])
                    for name, relative in PRODUCERS.items())
    failed = []
    for name, command in commands:
        root = roots[name].resolve()
        env = os.environ.copy()
        if name != "shared":
            # Imports remain checkout-local; no installation, network, or cross-repo copying.
            env["PYTHONPATH"] = os.pathsep.join([str(root / "src"), str(root), env.get("PYTHONPATH", "")])
        print(f"\n=== {name}: {command[-1]} ===", flush=True)
        try:
            proc = subprocess.run(command, cwd=root, env=env, check=False)
            status = proc.returncode
        except OSError as exc:
            print(f"NOT RUN {name}: {exc}", file=sys.stderr)
            status = 127
        print(f"{name}: {'PASS' if status == 0 else 'FAIL/UNVERIFIED'} (exit {status})", flush=True)
        if status != 0:
            failed.append(name)
    if failed:
        print(f"P5-17 CONTRACT ACCEPTANCE INCOMPLETE: {', '.join(failed)}")
        return 1
    print("P5-17 OFFLINE CONTRACT TESTS PASSED; hosted/browser parity remains unverified")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
