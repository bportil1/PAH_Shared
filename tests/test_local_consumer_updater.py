"""Offline integration tests for the optional local consumer updater."""

import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import venv


SCRIPT = Path(__file__).resolve().parents[1] / "tools" / "update_consumers.py"
ROOT = SCRIPT.parents[1]


def test_link_unlink_without_pip(tmp_path):
    repo = tmp_path / "ML_Lab"
    repo.mkdir()
    venv.EnvBuilder(with_pip=False).create(repo / ".venv")
    python = repo / ".venv" / "bin" / "python"
    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    missing = subprocess.run([str(python), "-m", "pip", "--version"], capture_output=True, env=env)
    assert missing.returncode != 0
    cmd = [sys.executable, str(SCRIPT), "link", "--repos-root", str(tmp_path), "--consumer", "ML_Lab"]
    result = subprocess.run(cmd, capture_output=True, text=True, env=env)
    assert result.returncode == 0, result.stderr + result.stdout
    imp = subprocess.run([str(python), "-c", "import pah_shared;print(pah_shared.__file__)"], capture_output=True, text=True, env=env)
    assert imp.returncode == 0
    assert str(ROOT / "src" / "pah_shared") in imp.stdout
    result = subprocess.run([sys.executable, str(SCRIPT), "status", "--repos-root", str(tmp_path), "--consumer", "ML_Lab"], capture_output=True, text=True)
    assert result.returncode == 0
    assert "LINKED" in result.stdout
    result = subprocess.run([sys.executable, str(SCRIPT), "unlink", "--repos-root", str(tmp_path), "--consumer", "ML_Lab"], capture_output=True, text=True)
    assert result.returncode == 0
    assert not list((repo / ".venv").rglob("00_pah_shared_local_dev.pth"))
    imp = subprocess.run([str(python), "-c", "import pah_shared"], capture_output=True, env=env)
    assert imp.returncode != 0


def test_refuses_unmanaged_link_file(tmp_path):
    spec = importlib.util.spec_from_file_location("local_updater", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    folder = tmp_path / "site-packages"
    folder.mkdir()
    fake = module.Consumer("sample", Path(sys.executable), folder)
    conflict = folder / module.PTH_NAME
    conflict.write_text("not ours", encoding="utf-8")
    assert not module.link(fake)
    assert not module.unlink(fake)
    assert conflict.read_text(encoding="utf-8") == "not ours"


def test_skip_missing_env_does_not_create_it(tmp_path):
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "link", "--repos-root", str(tmp_path), "--consumer", "pyPIQUE"],
        capture_output=True, text=True,
    )
    assert result.returncode != 0
    assert "SKIP" in result.stdout
    assert not (tmp_path / "pyPIQUE").exists()
