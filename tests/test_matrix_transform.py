import copy
import json
from pathlib import Path

import pytest

from pah_shared import (TableContractError, preview_matrix_transformations,
                        matrix_transformation_plan, extract_transformed_matrix,
                        profile_matrix_columns, grouped_matrix_columns, matrix_extraction_plan)


def fixture():
    s = json.loads((Path(__file__).parent / 'fixtures/table-view-v1.json').read_text())
    s['capabilities']['transform'] = True
    s['columns'].extend([
        {'id': 'start', 'title': 'Start', 'kind': 'text', 'statistical_type': 'timestamp'},
        {'id': 'end', 'title': 'End', 'kind': 'text', 'statistical_type': 'timestamp'},
    ])
    for r, pair in zip(s['rows'], [
        ('2026-12-09T08:00:00Z', '2026-12-09T08:00:15.250Z'),
        ('2026-12-09T01:00:00-07:00', '2026-12-09T08:01:00+00:00'),
        ('2026-12-09T23:59:59', '2026-12-10T00:00:01'),
        ('2026-12-09T08:01:00', '2026-12-09T08:00:00'),
    ]):
        r['values'].update(start=pair[0], end=pair[1])
    return s


def duration(**kw):
    return dict(op='derive_duration', start_column='start', end_column='end',
                column_id='elapsed', title='Elapsed', input_mode='timestamp',
                unit='seconds', negative_policy='missing') | kw


def test_preview_replay_grouping_and_raw_export():
    s = fixture()
    s['rows'][0]['display_values'] = {'samples': '10 units'}
    before = copy.deepcopy(s)
    ops = [dict(op='declare_type', column_id='samples', statistical_type='count'),
           dict(op='rename_column', column_id='samples', title='Count'), duration()]
    p = preview_matrix_transformations(s, ops)
    w = p['snapshot']
    assert w['source'] != s['source'] and w['view']['filters'] == []
    assert 'internal' not in w['rows'][0]['values']
    with pytest.raises(TableContractError, match='permit'):
        matrix_extraction_plan(w, column_ids=['elapsed'])
    assert [r['values']['elapsed'] for r in w['rows']] == [15.25, 60, 2, None]
    assert w['columns'][-1]['unit'] == 'seconds'
    stats = {x['column_id']: x for x in profile_matrix_columns(w)}
    assert stats['elapsed']['statistical_type'] == 'duration'
    assert stats['elapsed']['missing_count'] == 1
    assert 'elapsed' in grouped_matrix_columns(w)
    plan = matrix_transformation_plan(s, operations=ops, column_ids=['elapsed','samples'], row_ids=['r3','r1'])
    result = extract_transformed_matrix(s, json.loads(json.dumps(plan)))
    assert [c['id'] for c in result['columns']] == ['elapsed','samples']
    assert result['rows'] == [{'id':'r3','values':{'elapsed':2,'samples':30}}, {'id':'r1','values':{'elapsed':15.25,'samples':10}}]
    assert result['provenance']['plan'] == plan
    assert s == before
    result['provenance']['plan']['operations'][0]['statistical_type'] = 'binary'
    assert plan['operations'][0]['statistical_type'] == 'count'
    assert p['diagnostics'][-1]['counts']['negative'] == 1


@pytest.mark.parametrize('unit,factor', [('milliseconds',1000),('minutes',1/60),('hours',1/3600)])
def test_duration_units(unit,factor):
    w = preview_matrix_transformations(fixture(), [duration(unit=unit)])['snapshot']
    assert w['rows'][0]['values']['elapsed'] == pytest.approx(15.25*factor)


def test_invalid_missing_and_timezone_mismatch():
    s = fixture()
    del s['rows'][0]['values']['start']
    s['rows'][1]['values']['start'] = None
    s['rows'][2]['values']['end'] = 'not a timestamp'
    s['rows'][3]['values']['end'] += 'Z'
    p = preview_matrix_transformations(s,[duration()])
    assert 'elapsed' not in p['snapshot']['rows'][0]['values']
    assert all(r['values']['elapsed'] is None for r in p['snapshot']['rows'][1:])
    assert p['diagnostics'][0]['counts'] == {'computed':0,'absent':1,'null':1,'invalid':1,'mixed_timezone':1,'negative':0,'rollover':0}
    assert len(p['diagnostics'][0]['issues']) == 4


def test_explicit_time_of_day_rollover_and_keep():
    s = fixture()
    for c in s['columns'][-2:]: c['statistical_type'] = 'time_of_day'
    for r in s['rows']: r['values'].update(start='23:59:59.5',end='00:00:00.5')
    for policy, expected in [('missing',None),('keep',-86399),('next_day',1)]:
        p = preview_matrix_transformations(s,[duration(input_mode='time_of_day',negative_policy=policy)])
        assert p['snapshot']['rows'][0]['values']['elapsed'] == expected
        assert p['diagnostics'][0]['counts']['negative'] == 4
        assert p['diagnostics'][0]['counts']['rollover'] == (4 if policy=='next_day' else 0)


def test_edit_stable_identity_and_operation_order():
    s = fixture()
    edit = dict(op='set_cells', edits=[dict(row_id='r2',column_id='end',value='2026-12-09T08:02:00Z')])
    p = preview_matrix_transformations(s,[edit,duration()])
    assert p['snapshot']['rows'][1]['values']['elapsed'] == 120
    with pytest.raises(TableContractError,match='before deriving'):
        preview_matrix_transformations(s,[duration(),edit])
    assert s['rows'][1]['values']['end'] == '2026-12-09T08:01:00+00:00'


@pytest.mark.parametrize('op', [duration(start_column='end'), duration(start_column='internal'), duration(column_id='internal'),duration(unit='days'),duration(negative_policy='next_day'),duration(title='Start'),dict(op='declare_type',column_id='samples',statistical_type='free_text'),dict(op='set_cells',edits=[dict(row_id='r1',column_id='samples',value='bad')])])
def test_invalid_operations(op):
    s = fixture()
    before = copy.deepcopy(s)
    with pytest.raises(TableContractError): preview_matrix_transformations(s,[op])
    assert s == before


def test_opt_in_revision_and_layout_guards():
    s = fixture()
    plan = matrix_transformation_plan(s,operations=[duration()])
    s['source']['revision'] = 'changed'
    with pytest.raises(TableContractError,match='revision'): extract_transformed_matrix(s,plan)
    s = fixture()
    with pytest.raises(TableContractError): matrix_transformation_plan(s,operations=[duration()],column_ids=['internal'])
    s['capabilities']['transform'] = False
    with pytest.raises(TableContractError,match='permit'): preview_matrix_transformations(s,[duration()])
    s = fixture(); s['capabilities']['export'] = False
    with pytest.raises(TableContractError,match='permit'): preview_matrix_transformations(s,[duration()])
    s = fixture(); s['data_scope']='window'; s['rows']=s['rows'][:2]; s['window']={'offset':0,'total_filtered_rows':4}
    with pytest.raises(TableContractError,match='complete'): preview_matrix_transformations(s,[duration()])


def test_strict_temporal_formats_and_zero():
    s = fixture()
    s['rows'][0]['values'].update(start='2026-12-09T08:00:00+00:60')
    s['rows'][1]['values'].update(start='2026-12-09T08:00:00.1234567Z')
    s['rows'][2]['values'].update(start='2026-12-09T08:00:00.5', end='2026-12-09T08:00:00.5')
    p = preview_matrix_transformations(s, [duration()])
    assert [r['values']['elapsed'] for r in p['snapshot']['rows']] == [None,None,0,None]
    assert p['diagnostics'][0]['counts']['invalid'] == 2


def test_derived_values_cannot_be_overridden_and_plan_fields_are_strict():
    s = fixture()
    with pytest.raises(TableContractError, match='derived duration'):
        preview_matrix_transformations(s, [duration(), dict(op='set_cells', edits=[dict(row_id='r1',column_id='elapsed',value=9)])])
    plan = matrix_transformation_plan(s, operations=[duration()])
    plan['extra'] = True
    with pytest.raises(TableContractError, match='fields'):
        extract_transformed_matrix(s,plan)
