"""HDM-08: explicit ordered, sparse, multi-root projection contract."""
from copy import deepcopy
import pytest
from pah_shared import (HIERARCHICAL_SELECTION_SCHEMA, HIERARCHICAL_PROJECTION_PLAN_SCHEMA,
    make_hierarchical_extraction, validate_hierarchical_projection_plan,
    make_hierarchical_projected_child_matrix, locate_hierarchical_projected_cell,
    HierarchicalMatrixContractError)

SOURCE={'owner':'ml_lab','artifact_id':'source-a','revision':'rev-a'}

def extracted(parts, segments=None):
    segments=segments or [[{'index':i}] for i in range(len(parts))]
    recipe={'schema':HIERARCHICAL_SELECTION_SCHEMA,'source':SOURCE,'matrix_id':'matrix-parent',
        'cell':{'row_id':'row-1','column_id':'events'},'mode':'complete_subtree',
        'roots':[{'node_id':f'node-{i}','segments':part} for i,part in enumerate(segments)]}
    return make_hierarchical_extraction(recipe,source_text_sha256='sha256:'+'a'*64,
        roots=[{'json_text':v,'kind':'array' if v.startswith('[') else 'object','label':f'part-{i}'}
               for i,v in enumerate(parts)])

def plan(artifact,roots=None,columns=None):
    return {'schema':HIERARCHICAL_PROJECTION_PLAN_SCHEMA,
        'extraction_artifact_id':artifact['artifact_id'],
        'extraction_fingerprint':artifact['content_fingerprint'],
        'roots':roots if roots is not None else [{'root_index':0,'row_segments':None}],
        'columns':columns if columns is not None else ['attribute3','attribute6']}

def test_ordered_projection_pages_and_nested_cell():
    a=extracted(['[{"attribute3":"eop0","attribute6":["TEST Failed."],"junk":3},'
       '{"attribute3":"eop1","attribute6":["TEST Failed."]},'
       '{"attribute3":"eop2","attribute6":["TEST Failed."]},'
       '{"attribute3":"eop3","attribute6":["TEST passed."]}]'])
    p=plan(a,columns=['attribute6','attribute3'])
    assert validate_hierarchical_projection_plan(a,p)==p
    page=make_hierarchical_projected_child_matrix(a,p,offset=0,limit=2)
    tail=make_hierarchical_projected_child_matrix(a,p,offset=2,limit=2)
    entire=make_hierarchical_projected_child_matrix(a,p)
    assert entire['projection']=='explicit_subtree_projection'
    assert entire['scope']=='temporary_complete' and not entire['registered']
    assert page['rows']+tail['rows']==entire['rows']
    assert [c['key'] for c in entire['columns']]==['attribute6','attribute3']
    assert entire['row_count']==4 and page['next_offset']==2 and tail['next_offset'] is None
    row=entire['rows'][2];col=entire['columns'][0]
    cell=row['cells'][col['id']]
    assert cell['json_text']=='["TEST Failed."]'
    assert cell['kind']=='array' and cell['structured_ref']['row_id']==row['id']
    location=locate_hierarchical_projected_cell(a,p,root_index=0,segment=row['segment'],
        column_key=col['key'],row_id=row['id'],column_id=col['id'],expected_source=entire['source'])
    assert location['json_text']==cell['json_text']
    assert location['original_segments']==[{'index':0},{'index':2},{'key':'attribute6'}]
    assert len(entire['columns'])==2


def test_selective_rows_order_and_empty():
    a=extracted(['[{"x":1},{"x":2},{"x":3}]'])
    p=plan(a,roots=[{'root_index':0,'row_segments':[{'index':2},{'index':0}]}],columns=['x'])
    m=make_hierarchical_projected_child_matrix(a,p)
    assert [r['label'] for r in m['rows']]==['2','0']
    assert [r['cells'][m['columns'][0]['id']]['json_text'] for r in m['rows']]==['3','1']
    empty=plan(a,roots=[{'root_index':0,'row_segments':[]}],columns=['x'])
    m=make_hierarchical_projected_child_matrix(a,empty)
    assert m['row_count']==0 and m['rows']==[]
    assert m['source']!=make_hierarchical_projected_child_matrix(a,p)['source']


def test_multi_root_combined_and_schema_guard():
    a=extracted(['{"x":1,"arr":[1]}','{"x":2,"arr":[2]}'])
    p=plan(a,roots=[{'root_index':1,'row_segments':None},{'root_index':0,'row_segments':None}],
           columns=['arr','x'])
    combined=make_hierarchical_projected_child_matrix(a,p)
    assert [r['root_index'] for r in combined['rows']]==[1,0]
    assert [r['cells'][combined['columns'][1]['id']]['json_text'] for r in combined['rows']]==['2','1']
    assert combined['rows'][0]['original_segments']==[{'index':1}]
    mismatched=extracted(['{"x":1}','{"x":1,"y":2}'])
    with pytest.raises(HierarchicalMatrixContractError,match='Incompatible'):
        make_hierarchical_projected_child_matrix(mismatched,plan(mismatched,roots=p['roots'],columns=['x']))


def test_absent_null_and_large_number_lexemes():
    a=extracted(['[{"a":null,"n":1.234567890123456789,"deep":{"x":[]}},'
                 '{"a":"","n":900719925474099999999},{}]'])
    m=make_hierarchical_projected_child_matrix(a,plan(a,columns=['n','a','deep']))
    c={col['key']:col['id'] for col in m['columns']}
    assert m['rows'][0]['cells'][c['n']]['json_text']=='1.234567890123456789'
    assert m['rows'][1]['cells'][c['n']]['json_text']=='900719925474099999999'
    assert m['rows'][0]['cells'][c['a']]['kind']=='null'
    assert m['rows'][1]['cells'][c['a']]['json_text']=='""'
    assert m['rows'][2]['cells'][c['a']]=={'state':'absent'}
    assert m['rows'][0]['cells'][c['deep']]['kind']=='object'


def test_invalid_plans_and_forged_navigation_do_not_change_source():
    a=extracted(['[{"x":[1]},{"x":[2]}]'])
    p=plan(a,columns=['x'])
    base=deepcopy(a)
    invalid=[{'columns':['x','x']},{'columns':['missing']},
        {'roots':[{'root_index':0,'row_segments':[{'index':0},{'index':0}]}]},
        {'roots':[{'root_index':0,'row_segments':[{'index':999}]}]},
        {'extraction_artifact_id':'other'},{'extraction_fingerprint':'other'},
        {'roots':[{'root_index':0,'row_segments':[{'index':True}]}]}]
    for changes in invalid:
        with pytest.raises((ValueError, TypeError)):
            make_hierarchical_projected_child_matrix(a,{**p,**changes})
    m=make_hierarchical_projected_child_matrix(a,p)
    row=m['rows'][0];col=m['columns'][0]
    args={'root_index':0,'segment':row['segment'],'column_key':'x','row_id':row['id'],
          'column_id':col['id'],'expected_source':m['source']}
    for change in ({'row_id':'forged'},{'expected_source':SOURCE},
                   {'segment':{'index':1}},{'column_id':'forged'},
                   {'column_key':'missing'}):
        with pytest.raises(HierarchicalMatrixContractError):
            locate_hierarchical_projected_cell(a,p,**{**args,**change})
    bad=deepcopy(a);bad['roots'][0]['json_text']='[]'
    with pytest.raises(HierarchicalMatrixContractError):
        make_hierarchical_projected_child_matrix(bad,p)
    assert a==base
