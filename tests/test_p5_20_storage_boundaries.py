"""P5-20 storage assertions use isolated temporary projects only."""
import hashlib
import importlib.util
from pathlib import Path
import sqlite3
import tempfile
import unittest

SPEC = importlib.util.spec_from_file_location("storage", Path(__file__).resolve().parents[1] / "tools/p5_20_storage_boundaries.py")
mod = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(mod)


class StorageBoundaries(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.paths = [root / "project_a", root / "project_b"]
        self.projects = []
        for index, project in enumerate(self.paths):
            (project / "analysis/ml_lab").mkdir(parents=True)
            db = project / "analysis/ml_lab/experiments.sqlite3"
            with sqlite3.connect(db) as con:
                con.execute("CREATE TABLE sample(id INTEGER)")
            artifact = project / "artifacts" / "output.json"
            artifact.parent.mkdir()
            artifact.write_text('{"value": %s}' % index)
            self.projects.append({"id": str(index), "root": str(project),
                "stores": [{"owner": "ml_lab", "path": "analysis/ml_lab/experiments.sqlite3"}],
                "artifacts": [{"owner": "ml_lab", "path": "artifacts/output.json",
                  "sha256": hashlib.sha256(artifact.read_bytes()).hexdigest()}]})
        self.manifest = {"schema": mod.SCHEMA, "projects": self.projects}

    def test_clean_is_not_hosted_signoff(self):
        result = mod.inspect_manifest(self.manifest)
        self.assertEqual(result["status"], "STATIC_BOUNDARIES_PASS_HOSTED_UNVERIFIED")
        self.assertFalse(result["legacy_retirement_authorized"])
        self.assertEqual(result["hosted_isolation"], "UNVERIFIED")

    def test_tampered_artifact_rejected(self):
        (self.paths[0] / "artifacts/output.json").write_text("tampered")
        result = mod.inspect_manifest(self.manifest)
        self.assertEqual(result["status"], "FAIL")
        self.assertIn("digest mismatch", str(result["projects"][0]["issues"]))

    def test_symlink_escape_rejected(self):
        target = self.paths[0] / "artifacts/output.json"
        target.unlink()
        target.symlink_to(self.paths[1] / "artifacts/output.json")
        self.assertEqual(mod.inspect_manifest(self.manifest)["status"], "FAIL")

    def test_repeated_project_identity_and_path_traversal(self):
        self.projects[1]["id"] = "0"
        self.projects[0]["artifacts"][0]["path"] = "../project_b/artifacts/output.json"
        result = mod.inspect_manifest(self.manifest)
        self.assertEqual(result["status"], "FAIL")
        self.assertIn("repeated", str(result))
        self.assertIn("traverse", str(result))

    def test_hardlink_cross_project_alias_rejected(self):
        target = self.paths[1] / "artifacts/output.json"
        target.unlink()
        target.hardlink_to(self.paths[0] / "artifacts/output.json")
        self.projects[1]["artifacts"][0]["sha256"] = self.projects[0]["artifacts"][0]["sha256"]
        result = mod.inspect_manifest(self.manifest)
        self.assertEqual(result["status"], "FAIL")
        self.assertIn("same physical file", str(result))

    def test_invalid_sqlite_header_rejected(self):
        (self.paths[0] / "analysis/ml_lab/experiments.sqlite3").write_text("not sqlite")
        self.assertIn("SQLite header invalid", str(mod.inspect_manifest(self.manifest)))

    def test_invalid_empty_evidence_cannot_pass(self):
        for project in self.projects:
            project["stores"] = []
            project["artifacts"] = []
        self.assertEqual(mod.inspect_manifest(self.manifest)["status"], "FAIL")


if __name__ == "__main__":
    unittest.main()
