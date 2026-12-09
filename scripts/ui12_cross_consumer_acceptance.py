#!/usr/bin/env python3
"""Local UI-12 acceptance: no installs, remote discovery or application launches."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

REPOS = dict(shared='PAH_Shared', host='Project_Assistant_Host', ml='ML_Lab',
             pypique='pyPIQUE', code='Code_Repository_Cataloguer')
ASSETS = ('interactive_graph_view.mjs', 'interactive_graph_view.css', 'table_view.mjs',
          'table_component.mjs', 'table_exports.mjs', 'table.css')
PY_TESTS = {
    'shared': 'public_static_assets readonly_matrix table_view table_exports',
    'host': 'ui12_shared_assets ui11_shared_infrastructure pah_shared_quality_tables pah_shared_bootstrap mi07_job_artifact_instance_isolation mi08_multi_instance_boundaries ui05_workspace_projects ui06_workspace_published_artifacts ui07_workspace_instance_activity ui08_job_monitor_activity ui08b_workspace_sessions',
    'ml': 'hia11_visualization_contract graph_asset_cache_revision structured_whole_network wcs16_panel_consolidation',
    'pypique': 'su03_shared_graph_integration shared_graph_dependency_source_contract mx19c_numeric_edge_labels mx11_model_map_tqi_testing mx8_network_style_restore mx14_context_trace_and_weights',
    'code': 'ui12f05_call_network_view ui12f06_shared_graph_assets',
}
NODE_TESTS = {
    'shared': 'test_interactive_graph_view.mjs test_table_view.mjs test_table_exports.mjs test_graph_adapter.mjs',
    'host': 'uca11_scope_stale_acceptance.test.mjs',
    'ml': 'test_ui12f_association_workbench.mjs test_ui12f_structural_workbench.mjs',
    'pypique': 'test_su03_shared_graph_bridge.cjs test_su03_shared_graph_live_module.cjs',
    'code': 'test_ui12f05_repository_map_calls.cjs test_ui12f06_repository_map_workbench.cjs',
}
PROBE = '''import hashlib, json, pah_shared, sys
out = {}
for name in json.loads(sys.argv[1]):
    body = pah_shared.static_asset(name).read_bytes()
    if not body: raise ValueError("Empty asset")
    out[name] = hashlib.sha256(body).hexdigest()
print(json.dumps(out))
'''


def digest_assets(root):
    result = {}
    for name in ASSETS:
        body = (root / 'src/pah_shared/static' / name).read_bytes()
        if not body:
            raise ValueError(f'Empty source asset: {name}')
        result[name] = hashlib.sha256(body).hexdigest()
    return result


def clean_env():
    env = dict(os.environ)
    for key in ('PYTHONPATH', 'PYTHONHOME', 'PYTEST_ADDOPTS', 'PYTEST_PLUGINS', 'NODE_OPTIONS', 'NODE_PATH'):
        env.pop(key, None)
    env.update(PYTHONDONTWRITEBYTECODE='1', PIP_NO_INDEX='1', PYTEST_DISABLE_PLUGIN_AUTOLOAD='1')
    return env


def counts_xml(path):
    counts = dict(passed=0, failed=0, skipped=0)
    for case in ET.parse(path).getroot().iter('testcase'):
        kind = ('failed' if case.find('failure') is not None or case.find('error') is not None
                else 'skipped' if case.find('skipped') is not None else 'passed')
        counts[kind] += 1
    return counts


def counts_tap(output):
    counts = {}
    for key, label in [('passed', 'pass'), ('failed', 'fail'), ('skipped', 'skipped'), ('cancelled', 'cancelled'), ('todo', 'todo')]:
        matches = re.findall(r'^# ' + label + r' (\d+)\s*$', output, re.M)
        if not matches:
            raise ValueError('Missing Node TAP summary')
        counts[key] = int(matches[-1])
    counts['skipped'] += counts.pop('cancelled') + counts.pop('todo')
    return counts


def outcome(returncode, counts):
    if returncode or counts['failed'] or not sum(counts.values()):
        return 'FAIL'
    return 'INCOMPLETE' if counts['skipped'] or not counts['passed'] else 'PASS'


def run(argv, cwd, env):
    try:
        return subprocess.run([str(x) for x in argv], cwd=cwd, env=env, text=True,
                              errors='replace', capture_output=True, check=False)
    except OSError:
        return subprocess.CompletedProcess(argv, 127, '', '')


def probe_assets(python, expected, cwd, env):
    result = run([python, '-I', '-B', '-c', PROBE, json.dumps(ASSETS)], cwd, env)
    try:
        actual = json.loads(result.stdout) if result.returncode == 0 else {}
        return [name for name in ASSETS if actual.get(name) != expected[name]]
    except (ValueError, AttributeError):
        return list(ASSETS)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cluster', type=Path, required=True)
    parser.add_argument('--python', action='append', default=[], metavar='ROLE=PATH')
    parser.add_argument('--source-only', action='store_true', help='Source tests; installed parity remains unverified')
    parser.add_argument('--browser', action='store_true', help='Run existing local shared-browser tests')
    parser.add_argument('--report', type=Path, required=True, help='New JSON report outside checkouts')
    args = parser.parse_args(argv)
    repos = {k: args.cluster.expanduser().resolve() / v for k, v in REPOS.items()}
    overrides = {}
    for entry in args.python:
        role, sep, value = entry.partition('=')
        if not sep or role not in REPOS or not value or role in overrides:
            parser.error('Expected unique --python ROLE=PATH')
        # Preserve venv identity; do not resolve interpreter symlinks.
        overrides[role] = Path(value).expanduser().absolute()
    for role, repo in repos.items():
        if not repo.is_dir() or not (repo / 'pyproject.toml').is_file() or repo.is_symlink() or 'modules' in repo.resolve().parts:
            parser.error(f'Missing or non-standalone checkout: {role}')
    report_path = args.report.expanduser().absolute()
    if report_path.exists() or not report_path.parent.is_dir() or any(report_path.resolve().is_relative_to(p.resolve()) for p in repos.values()):
        parser.error('Report must be a new file outside source checkouts in an existing directory')
    try:
        expected = digest_assets(repos['shared'])
    except (OSError, ValueError):
        parser.error('Canonical shared assets missing or empty')
    graph = repos['shared'] / 'src/pah_shared/static/interactive_graph_view.mjs'
    node = shutil.which('node')
    base = clean_env()
    base.update(PAH_SHARED_GRAPH_MODULE=str(graph), PAH_SHARED_VIEW_MJS=str(graph))
    checks = []

    def record(role, check, status, **fields):
        checks.append(dict(role=role, check=check, status=status, **fields))
        print(f'{role}: {check}: {status}', flush=True)

    with tempfile.TemporaryDirectory(prefix='pah-ui12-') as temp:
        for role, repo in repos.items():
            python = overrides.get(role, Path(sys.executable) if args.source_only else repo / ('.venv/Scripts/python.exe' if os.name == 'nt' else '.venv/bin/python'))
            if not python.is_file():
                record(role, 'interpreter', 'INCOMPLETE', reason='Missing explicit or default interpreter')
                continue
            if args.source_only:
                record(role, 'installed_asset_parity', 'INCOMPLETE', reason='Source-only mode')
            else:
                different = probe_assets(python, expected, temp, base)
                record(role, 'installed_asset_parity', 'FAIL' if different else 'PASS', mismatched_assets=different)
            env = dict(base)
            env['PYTHONPATH'] = os.pathsep.join(str(p) for p in (repo, repo / 'src', repos['shared'] / 'src'))
            groups = [('python', [f'tests/test_{p}.py' for p in PY_TESTS[role].split()])]
            if role == 'shared' and args.browser:
                groups.append(('browser', ['tests/test_ui12c_graph_workbench_browser.py']))
            for name, paths in groups:
                missing = [p for p in paths if not (repo / p).is_file()]
                if missing:
                    record(role, name, 'FAIL', missing_tests=missing)
                    continue
                xml = Path(temp) / f'{role}-{name}.xml'
                result = run([python, '-B', '-m', 'pytest', '-q', '-p', 'no:cacheprovider', f'--junitxml={xml}', *paths], repo, env)
                try:
                    counts = counts_xml(xml)
                    record(role, name, outcome(result.returncode, counts), **counts, exit_code=result.returncode)
                except (OSError, ET.ParseError):
                    record(role, name, 'FAIL', exit_code=result.returncode, reason='No valid pytest report')
            paths = [f'tests/{p}' for p in NODE_TESTS[role].split()]
            missing = [p for p in paths if not (repo / p).is_file()]
            if missing or not node:
                record(role, 'node', 'FAIL' if missing else 'INCOMPLETE', missing_tests=missing, reason='Missing tests or Node interpreter')
                continue
            result = run([node, '--test', *paths], repo, env)
            try:
                counts = counts_tap(result.stdout)
                record(role, 'node', outcome(result.returncode, counts), **counts, exit_code=result.returncode)
            except ValueError:
                record(role, 'node', 'FAIL', exit_code=result.returncode, reason='No valid Node TAP summary')
    try:
        stable = digest_assets(repos['shared']) == expected
    except (OSError, ValueError):
        stable = False
    record('shared', 'source_asset_stability', 'PASS' if stable else 'FAIL')
    if not args.browser:
        record('shared', 'browser', 'INCOMPLETE', reason='Native browser not requested')
    record('host', 'live_workspace_and_consumer_acceptance', 'INCOMPLETE', reason='Requires running applications and manual acceptance')
    automated = [c for c in checks if c['check'] != 'live_workspace_and_consumer_acceptance' and (args.browser or c['check'] != 'browser')]
    status = ('FAIL' if any(c['status'] == 'FAIL' for c in checks) else
              'INCOMPLETE' if any(c['status'] != 'PASS' for c in automated) else 'PASS')
    report = dict(schema='pah.ui12-cross-consumer@1', automated_status=status,
                  full_acceptance=False, source_only=args.source_only, source_asset_sha256=expected,
                  excluded=['HSQA_DBN'], checks=checks)
    with report_path.open('x', encoding='utf-8') as f:
        json.dump(report, f, indent=2)
        f.write('\n')
    return 1 if status == 'FAIL' else 2 if status == 'INCOMPLETE' else 0


if __name__ == '__main__':
    raise SystemExit(main())
