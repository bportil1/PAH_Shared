"""Offline fixture-level parity check of Python and JS table-view contracts."""
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from pah_shared import select_view  # noqa: E402

fixture = json.loads((ROOT / "tests" / "fixtures" / "table-view-v1.json").read_text())
expected = {"page": select_view(fixture), "all": select_view(fixture, scope="all_matching")}
script = ROOT / "tests" / "emit_fixture_view.mjs"
try:
    result = subprocess.run(["node", str(script)], cwd=ROOT, capture_output=True, text=True, check=True)
except FileNotFoundError:
    raise SystemExit("Node is required to run the cross-language parity check")
actual = json.loads(result.stdout)
if actual != expected:
    print("Cross-language table view mismatch", file=sys.stderr)
    print(json.dumps({"python": expected, "js": actual}, indent=2), file=sys.stderr)
    raise SystemExit(1)
print("PASS Python/JavaScript table snapshot and selection parity (shared fixture)")
