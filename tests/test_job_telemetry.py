import json
import os
import pytest
from pah_shared.job_telemetry import exchange, PRODUCER_PROTOCOL_VERSION


def test_publication_and_noop(tmp_path, monkeypatch):
    monkeypatch.delenv('PAH_JOB_MONITOR_DIR', raising=False)
    assert exchange.begin('ml_lab', 'not opted in') is None
    with exchange.monitor_directory(tmp_path):
        with exchange.job_scope('ml_lab', 'outer') as parent:
            with exchange.job_scope('ml_lab', 'inner') as child:
                exchange.note('ml_lab', child, 'observed output')
                exchange.heartbeat('ml_lab', child, progress=.5)
    assert exchange.monitor_root() is None
    record, = list(tmp_path.glob('*.json'))
    payload = json.loads(record.read_text())
    assert payload['schema'] == 'pah.job-monitor.snapshot'
    assert payload['version'] == PRODUCER_PROTOCOL_VERSION == 1
    rows = {j['job_id']:j for j in payload['jobs']}
    assert rows[parent]['state'] == rows[child]['state'] == 'succeeded'
    assert rows[child]['parent_id'] == parent and rows[child]['progress'] == .5
    assert payload['outputs'][child][-1]['text'] == 'observed output'


def test_exception_propagates_and_scopes_restore(tmp_path, monkeypatch):
    monkeypatch.delenv('PAH_JOB_MONITOR_DIR', raising=False)
    with pytest.raises(RuntimeError, match='fixture failure'):
        with exchange.monitor_directory(tmp_path):
            with exchange.job_scope('pypique', 'failure'):
                raise RuntimeError('fixture failure')
    assert exchange.monitor_root() is None
    payload = json.loads(next(tmp_path.glob('*.json')).read_text())
    assert payload['jobs'][0]['state'] == 'failed'


def test_child_environment_preserves_monitor_without_path_injection(tmp_path, monkeypatch):
    monkeypatch.setenv('PYTHONPATH', '/foreign/host')
    monkeypatch.setenv('PYTHONHOME', '/foreign/python')
    monkeypatch.delenv('PAH_JOB_MONITOR_DIR', raising=False)
    with exchange.monitor_directory(tmp_path/'instance'):
        env = exchange.subprocess_monitor_env(tmp_path/'project')
    assert env['PAH_JOB_MONITOR_DIR'] == str((tmp_path/'instance').resolve())
    assert 'PYTHONPATH' not in env and 'PYTHONHOME' not in env
    assert exchange.subprocess_monitor_env(tmp_path)['PAH_JOB_MONITOR_DIR'] == str(tmp_path/'.pah/job_monitor')
    assert os.environ['PYTHONPATH'] == '/foreign/host'
