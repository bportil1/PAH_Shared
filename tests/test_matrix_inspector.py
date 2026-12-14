import copy
import json
from pathlib import Path

import pytest

from pah_shared import matrix_column_profile, TableContractError, matrix_extraction_plan, extract_matrix
from pah_shared.matrix_transform import preview_matrix_transformations


def fixture():
    return json.loads((Path(__file__).parent / 'fixtures/table-view-v1.json').read_text())


def test_complete_profile_is_read_only_and_excludes_hidden_values():
    s = fixture()
    before = copy.deepcopy(s)
    p = matrix_column_profile(s)
    assert p['coverage'] == {'scope': 'complete', 'row_count': 4}
    assert p['source'] == s['source']
    assert [c['column_id'] for c in p['columns']] == ['candidate','distance','samples']
    assert p['columns'][1]['missing_count'] == 1
    assert 'secret' not in json.dumps(p)
    assert 'rows' not in p
    p['source']['revision'] = 'changed'
    assert s == before


def test_window_rejected_and_selection_capabilities_preserved():
    s = fixture()
    s['capabilities']['select'] = False
    s['capabilities']['export'] = False
    assert matrix_column_profile(s)['capabilities'] == {'select': False, 'export': False}
    s.update(data_scope='window', rows=s['rows'][:2], window={'offset':0,'total_filtered_rows':4})
    with pytest.raises(TableContractError, match='complete'):
        matrix_column_profile(s)


def test_preview_profile_distinct_revision_and_nonexportable():
    s = fixture()
    s['capabilities'].update(edit=True, transform=True)
    p = matrix_column_profile(preview_matrix_transformations(s, [{'op':'rename_column','column_id':'candidate','title':'Label'}])['snapshot'])
    assert p['source'] != s['source']
    assert p['capabilities'] == {'select': True,'export':False}
    assert p['columns'][0]['title'] == 'Label'


def test_owner_finalizes_explicit_layout_not_display_filter():
    s = fixture()
    p = matrix_column_profile(s)
    plan = matrix_extraction_plan(s, column_ids=['samples','candidate'])
    assert plan['source'] == p['source']
    result = extract_matrix(s, plan)
    assert [c['id'] for c in result['columns']] == ['samples','candidate']
    assert len(result['rows']) == 4
    s['source']['revision'] = 'new'
    with pytest.raises(TableContractError,match='revision'):
        extract_matrix(s, plan)


def test_owner_inference_is_separate_from_declared_type_and_storage():
    s = fixture()
    before = copy.deepcopy(s)
    p = matrix_column_profile(s, inference={'candidate': {'statistical_type': 'continuous', 'reason': 'Numeric text'}})
    c = p['columns'][0]
    assert c['storage_kind'] == 'text'
    assert c['statistical_type'] == 'unspecified'
    assert c['inferred_statistical_type'] == 'continuous'
    assert c['inference_reason'] == 'Numeric text'
    assert s == before
    assert 'inferred_statistical_type' not in matrix_column_profile(s)['columns'][0]


@pytest.mark.parametrize('inference', [
    {'unknown': {'statistical_type': 'continuous', 'reason': 'x'}},
    {'candidate': {'statistical_type': 'invalid', 'reason': 'x'}},
    {'candidate': {'statistical_type': 'nominal', 'reason': ''}},
    {'candidate': {'statistical_type': 'nominal'}},
    {'candidate': {'statistical_type': 'nominal', 'reason': 'x', 'raw': 'secret'}},
])
def test_invalid_owner_inference_rejected(inference):
    with pytest.raises(TableContractError):
        matrix_column_profile(fixture(), inference=inference)
