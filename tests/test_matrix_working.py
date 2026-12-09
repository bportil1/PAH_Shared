import copy
import json
from pathlib import Path

import pytest

from pah_shared import (TableContractError, extract_matrix, grouped_matrix_columns,
                        matrix_extraction_plan, profile_matrix_columns)


def fixture():
    return json.loads((Path(__file__).parent / "fixtures/table-view-v1.json").read_text())


def test_profile_complete_not_page_and_missingness():
    s = fixture()
    del s['rows'][0]['values']['distance']
    p = {v['column_id']: v for v in profile_matrix_columns(s)}
    assert set(p) == {'candidate', 'distance', 'samples'}
    assert p['distance']['row_count'] == 4
    assert p['distance']['absent_count'] == p['distance']['null_count'] == 1
    assert p['distance']['missing_count'] == p['distance']['unique_count'] == 2
    assert p['samples']['statistical_type'] == 'unspecified'
    assert p['samples']['storage_kind'] == 'integer'


def test_group_stable_and_extraction_exact_order():
    s = fixture()
    s['columns'][0]['statistical_type'] = 'nominal'
    s['columns'][1]['statistical_type'] = 'continuous'
    s['columns'][2]['statistical_type'] = 'continuous'
    order = grouped_matrix_columns(s, column_ids=['distance', 'candidate', 'samples'])
    assert order == ['distance', 'samples', 'candidate']
    before = copy.deepcopy(s)
    plan = matrix_extraction_plan(s, column_ids=order)
    out = extract_matrix(s, plan)
    assert [c['id'] for c in out['columns']] == order
    assert [r['id'] for r in out['rows']] == ['r1', 'r2', 'r3', 'r4']
    assert list(out['rows'][0]['values']) == order
    assert out['rows'][2]['values']['distance'] is None
    assert s == before
    out['columns'][0]['title'] = 'Changed'
    out['rows'][0]['values']['distance'] = 42
    out['provenance']['plan']['source']['revision'] = 'different'
    assert s == before
    assert plan['source'] == before['source']


def test_explicit_row_order_and_absent_cells():
    s = fixture()
    del s['rows'][0]['values']['distance']
    plan = matrix_extraction_plan(s, column_ids=['distance'], row_ids=['r3', 'r1'])
    assert extract_matrix(s, plan)['rows'] == [
        {'id': 'r3', 'values': {'distance': None}}, {'id': 'r1', 'values': {}}]
    assert extract_matrix(s, matrix_extraction_plan(s, column_ids=['samples'], row_ids=[]))['rows'] == []


@pytest.mark.parametrize('ids', [['internal'], ['samples', 'samples'], ['unknown'], []])
def test_invalid_columns(ids):
    with pytest.raises(TableContractError):
        matrix_extraction_plan(fixture(), column_ids=ids)


def test_revision_and_permission_and_window_rejection():
    s = fixture()
    plan = matrix_extraction_plan(s, column_ids=['samples'])
    s['source']['revision'] = 'new'
    with pytest.raises(TableContractError, match='revision'):
        extract_matrix(s, plan)
    s['source']['revision'] = plan['source']['revision']
    s['capabilities']['export'] = False
    with pytest.raises(TableContractError, match='permit'):
        extract_matrix(s, plan)
    s['data_scope'] = 'window'
    s['rows'] = s['rows'][:2]
    s['window'] = {'offset': 0, 'total_filtered_rows': 4}
    with pytest.raises(TableContractError, match='complete'):
        profile_matrix_columns(s)


def test_constant_near_constant_and_empty():
    s = fixture()
    s['rows'] = [{'id': str(i), 'values': {'candidate': 'a', 'samples': int(i == 0)}} for i in range(20)]
    p = {v['column_id']: v for v in profile_matrix_columns(s)}
    assert p['candidate']['constant']
    assert p['samples']['near_constant'] and p['samples']['dominant_value_rate'] == .95
    assert p['distance']['all_missing'] and not p['distance']['constant']
    s['rows'] = []
    assert profile_matrix_columns(s)[0]['missing_rate'] is None


def test_incompatible_type_declaration_and_bad_plan():
    s = fixture()
    s['columns'][0]['statistical_type'] = 'continuous'
    with pytest.raises(TableContractError, match='statistical_type'):
        profile_matrix_columns(s)
    plan = matrix_extraction_plan(s, column_ids=['samples'])
    plan['extra'] = 'unexpected'
    with pytest.raises(TableContractError, match='fields'):
        extract_matrix(s, plan)
