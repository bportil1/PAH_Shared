"""HDM-07: typed temporary DataMatrix contracts and non-destructive projection."""
from copy import deepcopy
from pah_shared import (HIERARCHICAL_SELECTION_SCHEMA, HIERARCHICAL_CHILD_MATRIX_SCHEMA,
    make_hierarchical_extraction, make_hierarchical_child_matrix,
    locate_hierarchical_child_cell, HierarchicalMatrixContractError)
import pytest

SOURCE={'owner':'ml_lab','artifact_id':'source-a','revision':'rev-a'}

def artifact(payload, root_segments=None):
    selected=[] if root_segments is None else root_segments
    recipe={'schema':HIERARCHICAL_SELECTION_SCHEMA,'source':SOURCE,'matrix_id':'parent',
            'cell':{'row_id':'r','column_id':'c'},'mode':'complete_subtree',
            'roots':[{'node_id':'node-1','segments':selected}]}
    return make_hierarchical_extraction(recipe,source_text_sha256='sha256:'+'a'*64,
             roots=[{'json_text':payload,'kind':'array' if payload.startswith('[') else 'object','label':'events'}])

def test_four_event_records_complete_and_window_stable_identifiers():
    a=artifact('[{"attribute1":"","attribute3":"eop0","attribute6":["TEST Failed."]},'
        '{"attribute3":"eop1","attribute6":["TEST Failed."]},'
        '{"attribute3":"eop2","attribute6":["TEST Failed."]},'
        '{"attribute3":"eop3","attribute6":["TEST passed."]}]')
    p1=make_hierarchical_child_matrix(a,root_index=0,offset=0,limit=2)
    p2=make_hierarchical_child_matrix(a,root_index=0,offset=2,limit=2)
    full=make_hierarchical_child_matrix(a,root_index=0)
    assert full['schema']==HIERARCHICAL_CHILD_MATRIX_SCHEMA
    assert p1['scope']=='read_only_window' and full['scope']=='temporary_complete'
    assert not full['registered'] and full['row_count']==4 and full['next_offset'] is None
    assert p1['next_offset']==2 and p2['next_offset'] is None
    assert full['rows']==p1['rows']+p2['rows']
    assert p1['columns']==p2['columns']==full['columns']
    cols={c['key']:c['id'] for c in full['columns']}
    assert full['rows'][1]['cells'][cols['attribute1']]=={'state':'absent'}
    assert full['rows'][0]['cells'][cols['attribute1']]['json_text']=='""'
    nested=full['rows'][2]['cells'][cols['attribute6']]
    assert nested['kind']=='array' and nested['json_text']=='["TEST Failed."]'
    assert nested['structured_ref']['segments']==[{'index':2},{'key':'attribute6'}]
    found=locate_hierarchical_child_cell(a,root_index=0,
        segment=full['rows'][2]['segment'],column_key='attribute6',
        row_id=full['rows'][2]['id'],column_id=cols['attribute6'],expected_source=full['source'])
    assert found['json_text']==nested['json_text']
    assert found['original_segments']==[{'index':2},{'key':'attribute6'}]
    assert 'table-v1' not in full['schema']


def test_explicit_null_empty_absent_and_numeric_lexemes():
    a=artifact('[{"a":null,"b":{},"n":1.234567890123456789},'
               '{"a":"","b":[],"n":900719925474099999999},{}]')
    m=make_hierarchical_child_matrix(a,root_index=0)
    col={c['key']:c['id'] for c in m['columns']}
    assert m['rows'][0]['cells'][col['a']]['kind']=='null'
    assert m['rows'][1]['cells'][col['a']]['json_text']=='""'
    assert m['rows'][2]['cells'][col['a']]['state']=='absent'
    assert m['rows'][0]['cells'][col['b']]['kind']=='object'
    assert m['rows'][1]['cells'][col['b']]['kind']=='array'
    assert m['rows'][0]['cells'][col['n']]['json_text']=='1.234567890123456789'
    assert m['rows'][1]['cells'][col['n']]['json_text']=='900719925474099999999'
    assert not m['rows'][2]['cells'][col['n']].get('structured_ref')


def test_object_collections_single_record_and_empty_collections():
    a=artifact('{"eop0":{"v":1},"eop1":{"v":2}}')
    m=make_hierarchical_child_matrix(a,root_index=0)
    assert m['projection']=='object_records'
    assert [r['label'] for r in m['rows']]==['eop0','eop1']
    assert m['rows'][0]['original_segments']==[{'key':'eop0'}]
    one=make_hierarchical_child_matrix(artifact('{"x":{"deep":[1]},"flag":false}',[{'index':2}]),root_index=0)
    assert one['projection']=='single_record' and one['row_count']==1
    assert one['rows'][0]['original_segments']==[{'index':2}]
    deepcol=next(c for c in one['columns'] if c['key']=='x')
    found=locate_hierarchical_child_cell(artifact('{"x":{"deep":[1]},"flag":false}',[{'index':2}]),
        root_index=0,segment=one['rows'][0]['segment'],column_key='x',
        row_id=one['rows'][0]['id'],column_id=deepcol['id'],expected_source=one['source'])
    assert found['original_segments']==[{'index':2},{'key':'x'}]
    empty=make_hierarchical_child_matrix(artifact('[]'),root_index=0)
    assert empty['columns']==[] and empty['rows']==[] and empty['row_count']==0
    assert make_hierarchical_child_matrix(artifact('{}'),root_index=0)['rows'][0]['cells']=={}


def test_refuse_nonrecord_arrays_stale_refs_and_tampering():
    with pytest.raises(HierarchicalMatrixContractError,match='only record'):
        make_hierarchical_child_matrix(artifact('[{"x":2},null]'),root_index=0)
    a=artifact('[{"x":{"z":true}},{"q":null}]')
    m=make_hierarchical_child_matrix(a,root_index=0)
    col=next(c for c in m['columns'] if c['key']=='x')
    r=m['rows'][0]
    args={'root_index':0,'segment':r['segment'],'column_key':'x','row_id':r['id'],
          'column_id':col['id'],'expected_source':m['source']}
    for key,value in [('row_id','forged'),('column_id','forged'),('expected_source',SOURCE),
                      ('segment',{'index':99}),('column_key','nonexistent')]:
        with pytest.raises(HierarchicalMatrixContractError):
            locate_hierarchical_child_cell(a,**{**args,key:value})
    with pytest.raises(HierarchicalMatrixContractError,match='absent'):
        locate_hierarchical_child_cell(a,**{**args,'row_id':m['rows'][1]['id'],
                                            'segment':m['rows'][1]['segment']})
    changed=deepcopy(a);changed['roots'][0]['json_text']='[{"x":{}}]'
    with pytest.raises(HierarchicalMatrixContractError):
        make_hierarchical_child_matrix(changed,root_index=0)
    for values in ({'offset':-1,'limit':1},{'offset':0,'limit':0},
                   {'offset':1,'limit':None}):
        with pytest.raises(HierarchicalMatrixContractError):
            make_hierarchical_child_matrix(a,root_index=0,**values)
