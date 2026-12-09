import copy
import csv
from hashlib import sha256
from io import StringIO

import pytest

from pah_shared import TableContractError, matrix_workbench_preview, matrix_workbench_export
from test_matrix_transform import fixture, duration


def preview(s, ops=None, page=0, size=2):
    return matrix_workbench_preview(s, dict(source=s['source'], operations=ops or [], page=page, page_size=size))


def request(s, p, **kw):
    return dict(source=s['source'], working_source=p['working_source'], operations=p['operations'],
                column_ids=['elapsed','candidate','distance'],row_ids=None,format='csv') | kw


@pytest.mark.parametrize('fmt,sep',[('csv',','),('tsv','\t')])
def test_exact_final_export(fmt,sep):
    s=fixture()
    s['rows'][0]['values']['candidate']='a,"b"\n\tUnicode é'
    s['rows'][0]['display_values']={'distance':'rounded'}
    s['rows'][1]['values']['candidate']=''
    del s['rows'][2]['values']['candidate']
    before=copy.deepcopy(s)
    ops=[dict(op='set_cells',edits=[dict(row_id='r4',column_id='candidate',value='=literal')]),duration()]
    p=preview(s,ops)
    assert len(p['rows'])==2 and p['profile']['coverage']['row_count']==4
    assert p['profile']['columns'][-1]['unique_count']==3
    result=matrix_workbench_export(s,request(s,p,format=fmt,row_ids=['r4','r3','r1','r2']))
    lines=list(csv.reader(StringIO(result['text']),delimiter=sep))
    assert lines==[['Elapsed','Candidate','Wasserstein'],['','=literal','0.13'],['2.0','',''],['15.25','a,"b"\n\tUnicode é','0.15'],['60.0','','0.09']]
    m=result['manifest']
    assert m['row_ids']==['r4','r3','r1','r2']
    assert m['missing_cells']=={'index_base':0,'absent':[[1,1]],'null':[[0,0],[1,2]]}
    assert m['sha256']==sha256(result['text'].encode()).hexdigest()
    assert m['columns'][0]['unit']=='seconds'
    assert m['provenance']['plan']['operations']==ops
    assert s==before


def test_display_page_is_not_export_selection():
    s=fixture(); p=preview(s,[duration()],page=1,size=1)
    result=matrix_workbench_export(s,request(s,p))
    assert result['manifest']['row_ids']==['r1','r2','r3','r4']
    assert p['rows'][0]['id']=='r2'
    assert all('internal' not in r['values'] for r in p['rows'])
    assert len(result['text'].splitlines())==5


@pytest.mark.parametrize('field,value',[('working_source',{}),('operations',[]),('source',{}),('column_ids',['internal']),('row_ids',['r9']),('format','xlsx')])
def test_reject_mismatched_or_invalid_request(field,value):
    s=fixture();p=preview(s,[duration()]);r=request(s,p);r[field]=value
    with pytest.raises(TableContractError):matrix_workbench_export(s,r)


@pytest.mark.parametrize('cap',['transform','export','select'])
def test_owner_permission(cap):
    s=fixture();p=preview(s,[duration()]);s['capabilities'][cap]=False
    with pytest.raises(TableContractError):preview(s)
    with pytest.raises(TableContractError):matrix_workbench_export(s,request(s,p))


def test_duplicate_titles_and_stale_source():
    s=fixture();p=preview(s,[duration()]);s['source']['revision']='new'
    with pytest.raises(TableContractError,match='revision'):matrix_workbench_export(s,request(fixture(),p))
    s=fixture();s['columns'][1]['title']='Candidate';p=preview(s,[duration()])
    with pytest.raises(TableContractError,match='Duplicate export'):matrix_workbench_export(s,request(s,p))


def test_empty_rows_and_invalid_page():
    s=fixture();s['rows']=[];p=preview(s,[duration()]);r=matrix_workbench_export(s,request(s,p))
    assert r['text']=='Elapsed,Candidate,Wasserstein\r\n'
    assert r['manifest']['row_ids']==[]
    with pytest.raises(TableContractError):preview(s,page=1)
