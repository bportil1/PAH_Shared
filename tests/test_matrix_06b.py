"""Temporal arithmetic and replay/export acceptance at the shared boundary."""
import copy
import csv
from io import StringIO

import pytest

from pah_shared import (preview_matrix_transformations, matrix_workbench_export,
                        decode_matrix_delimited_records, MATRIX_NULL_ENCODING_SCHEMA)
from test_matrix_transform import fixture, duration


@pytest.mark.parametrize('unit,expected', [('seconds', 1e-6), ('milliseconds', .001),
                                         ('minutes', 1/60_000_000), ('hours', 1/3_600_000_000)])
def test_microsecond_rollover_is_exact_before_conversion(unit, expected):
    s = fixture()
    for col in s['columns'][-2:]: col['statistical_type'] = 'time_of_day'
    for row in s['rows']: row['values'].update(start='23:59:59.999999', end='00:00:00')
    p = preview_matrix_transformations(s, [duration(input_mode='time_of_day', negative_policy='next_day', unit=unit)])
    assert p['snapshot']['rows'][0]['values']['elapsed'] == expected
    assert p['diagnostics'][0]['counts']['rollover'] == 4


def test_offset_boundaries_and_missing_states_replay():
    s = fixture()
    pairs = [('0001-01-01T00:00:00+01:00','0001-01-01T00:00:00.000001+01:00'),
             ('9999-12-31T23:59:59-01:00','9999-12-31T23:59:59.000001-01:00'),
             ('2026-12-14T08:00:00+01:00','2026-12-14T07:00:00.000001Z'),
             ('2026-12-14T08:00:00Z','2026-12-14T08:00:00')]
    for r,(a,b) in zip(s['rows'],pairs): r['values'].update(start=a,end=b)
    for id_, val in [('r5', {}), ('r6', {'start':None}), ('r7', {'start':'','end':'2026-12-14T08:00:00'})]:
        s['rows'].append({'id':id_, 'values':val})
    s['rows'][-2]['values']['end']='2026-12-14T08:00:00'
    before=copy.deepcopy(s)
    ops=[duration(),dict(op='rename_column',column_id='elapsed',title='Elapsed seconds')]
    p=preview_matrix_transformations(s,ops)
    vals=[r['values'] for r in p['snapshot']['rows']]
    assert [v.get('elapsed') for v in vals] == [1e-6]*3+[None]*4
    assert 'elapsed' not in vals[4] and all('elapsed' in vals[i] for i in (3,5,6))
    assert p['diagnostics'][0]['counts']==dict(computed=3,absent=1,null=1,invalid=1,mixed_timezone=1,negative=0,rollover=0)
    for fmt in ('csv','tsv'):
        out=matrix_workbench_export(s,dict(source=s['source'],working_source=p['snapshot']['source'],operations=ops,column_ids=['elapsed','start'],row_ids=None,format=fmt),value_encoding=MATRIX_NULL_ENCODING_SCHEMA)
        decoded=decode_matrix_delimited_records(csv.reader(StringIO(out['text'],newline=''),delimiter=',' if fmt=='csv' else '\t'),out['manifest'])
        assert decoded['rows']==[{'id':r['id'],'values':{k:v for k,v in r['values'].items() if k in ('elapsed','start')}} for r in p['snapshot']['rows']]
        assert decoded['provenance']['diagnostics']==p['diagnostics']
    assert s==before


def test_pre_fix_preview_revision_is_not_accepted_for_finalization():
    import hashlib
    import json
    from pah_shared import TableContractError
    s=fixture(); ops=[duration()]
    old=hashlib.sha256(json.dumps({'source':s['source'],'operations':ops},sort_keys=True,ensure_ascii=True,allow_nan=False).encode()).hexdigest()
    with pytest.raises(TableContractError,match='Working revision changed'):
        matrix_workbench_export(s,dict(source=s['source'],working_source={'owner':s['source']['owner'],'artifact_id':f'matrix-working:{old}','revision':f'sha256:{old}'},operations=ops,column_ids=['elapsed'],row_ids=None,format='csv'))
