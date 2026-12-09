"""Acceptance runner must not conflate successful source tests with installed parity."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import venv

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('ui12_runner', ROOT / 'scripts/ui12_cross_consumer_acceptance.py')
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)


def test_outcomes_and_excluded_repository():
    assert 'HSQA_DBN' not in runner.REPOS.values()
    assert runner.outcome(0, dict(passed=5, failed=0, skipped=0)) == 'PASS'
    assert runner.outcome(0, dict(passed=5, failed=0, skipped=1)) == 'INCOMPLETE'
    assert runner.outcome(1, dict(passed=5, failed=0, skipped=0)) == 'FAIL'
    assert runner.outcome(0, dict(passed=0, failed=0, skipped=0)) == 'FAIL'


def test_xml_and_tap_counts(tmp_path):
    xml = tmp_path / 'result.xml'
    xml.write_text('<testsuites><testsuite><testcase/><testcase><skipped/></testcase><testcase><error/></testcase></testsuite></testsuites>')
    assert runner.counts_xml(xml) == dict(passed=1, skipped=1, failed=1)
    assert runner.counts_tap('# pass 4\n# fail 0\n# skipped 1\n# cancelled 0\n# todo 2\n') == dict(passed=4, failed=0, skipped=3)
    with pytest.raises(ValueError):
        runner.counts_tap('# pass 4\n')


def test_source_hash_rejects_empty_asset(tmp_path):
    static = tmp_path / 'src/pah_shared/static'
    static.mkdir(parents=True)
    for asset in runner.ASSETS:
        (static / asset).write_bytes(asset.encode())
    assert len(runner.digest_assets(tmp_path)) == len(runner.ASSETS)
    (static / runner.ASSETS[0]).write_bytes(b'')
    with pytest.raises(ValueError):
        runner.digest_assets(tmp_path)


def test_installed_probe_isolated_from_pythonpath_and_detects_stale_bytes(tmp_path):
    # A local disposable venv, no pip or external downloads. Fixture package is not a real install.
    env_dir = tmp_path / 'venv'
    venv.EnvBuilder(with_pip=False).create(env_dir)
    python = env_dir / ('Scripts/python.exe' if sys.platform == 'win32' else 'bin/python')
    site = Path(subprocess.check_output([str(python), '-I', '-c', 'import sysconfig; print(sysconfig.get_path("purelib"))'], text=True).strip())
    source = tmp_path / 'source'
    static = source / 'src/pah_shared/static'
    static.mkdir(parents=True)
    package = site / 'pah_shared'
    package.mkdir()
    (package / '__init__.py').write_text('from pathlib import Path\ndef static_asset(name): return Path(__file__).parent / name\n__version__ = "0.4.0"\n')
    for name in runner.ASSETS:
        (static / name).write_bytes(name.encode())
        (package / name).write_bytes(name.encode())
    expected = runner.digest_assets(source)
    shadow = tmp_path / 'shadow'
    shadow.mkdir()
    (shadow / 'pah_shared.py').write_text('raise RuntimeError("must not import shadow")\n')
    env = runner.clean_env()
    env['PYTHONPATH'] = str(shadow)
    assert runner.probe_assets(python, expected, shadow, env) == []
    (package / runner.ASSETS[0]).write_bytes(b'stale same version')
    assert runner.probe_assets(python, expected, shadow, env) == [runner.ASSETS[0]]
    (package / runner.ASSETS[0]).unlink()
    assert runner.probe_assets(python, expected, shadow, env) == list(runner.ASSETS)


def test_clean_environment(monkeypatch):
    for key in ('PYTHONPATH', 'PYTHONHOME', 'PYTEST_ADDOPTS', 'PYTEST_PLUGINS', 'NODE_OPTIONS', 'NODE_PATH'):
        monkeypatch.setenv(key, 'injected')
    env = runner.clean_env()
    assert not any(key in env for key in ('PYTHONPATH', 'PYTHONHOME', 'PYTEST_ADDOPTS', 'PYTEST_PLUGINS', 'NODE_OPTIONS', 'NODE_PATH'))
    assert env['PIP_NO_INDEX'] == '1'
