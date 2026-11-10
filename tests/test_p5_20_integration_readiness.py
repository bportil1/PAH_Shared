"""P5-20 readiness never implies full deployment acceptance."""
import importlib.util
from pathlib import Path
import tempfile
import unittest

SPEC = importlib.util.spec_from_file_location("p520", Path(__file__).resolve().parents[1] / "tools/p5_20_integration_readiness.py")
mod = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(mod)


class ReadinessTests(unittest.TestCase):
    def test_all_missing_is_incomplete(self):
        with tempfile.TemporaryDirectory() as tmp:
            roots = {name: Path(tmp) / name for name in mod.CHECKPOINTS}
            result = mod.inspect(roots)
            self.assertEqual(result["readiness"], "INCOMPLETE_OR_UNVERIFIED")
            self.assertFalse(result["legacy_retirement_authorized"])
            self.assertEqual(result["hosted_browser"], "UNVERIFIED")

    def test_presence_never_counts_as_test_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            roots = {name: Path(tmp) / name for name in mod.CHECKPOINTS}
            for name, root in roots.items():
                for rel in mod.CHECKPOINTS[name]:
                    target = root / rel
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_text("fixture", encoding="utf-8")
            result = mod.inspect(roots)
            for entry in result["repositories"].values():
                self.assertEqual(entry["checkpoint"], "PRESENT_NOT_VERIFIED")
                self.assertEqual(entry["tests"], "NOT_RUN")
            self.assertEqual(result["readiness"], "INCOMPLETE_OR_UNVERIFIED")

    def test_missing_one_checkpoint_detected(self):
        with tempfile.TemporaryDirectory() as tmp:
            roots = {name: Path(tmp) / name for name in mod.CHECKPOINTS}
            for root in roots.values(): root.mkdir()
            result = mod.inspect(roots)
            self.assertIn("tests/test_p519_source_change_acceptance.py", result["repositories"]["code_analyzer"]["missing"])

    def test_symlinked_checkpoint_is_not_accepted(self):
        with tempfile.TemporaryDirectory() as tmp:
            roots = {name: Path(tmp) / name for name in mod.CHECKPOINTS}
            root = roots["shared"]
            root.mkdir()
            (root / "tests").mkdir()
            external = Path(tmp) / "other.txt"
            external.write_text("fixture")
            (root / "tests/test_plot_adapter.mjs").symlink_to(external)
            result = mod.inspect(roots)
            self.assertIn("tests/test_plot_adapter.mjs", result["repositories"]["shared"]["missing"])

if __name__ == "__main__": unittest.main()
