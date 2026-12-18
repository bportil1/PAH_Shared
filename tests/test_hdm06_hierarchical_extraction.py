"""HDM-06: portable detached artifact integrity without source resolution."""
from copy import deepcopy
import json
import pytest
from pah_shared import (HIERARCHICAL_SELECTION_SCHEMA, HIERARCHICAL_EXTRACTION_SCHEMA,
                        HierarchicalMatrixContractError, make_hierarchical_extraction,
                        validate_hierarchical_extraction)

SOURCE={'owner':'ml_lab','artifact_id':'source-a','revision':'file-rev'}

def selected(*nodes):
    return {'schema':HIERARCHICAL_SELECTION_SCHEMA,'source':SOURCE,'matrix_id':'matrix-a',
            'cell':{'row_id':'row-a','column_id':'col-a'},'mode':'complete_subtree',
            'roots':[{'node_id':f'node-{i}','segments':path} for i,path in enumerate(nodes)]}


def make():
    return make_hierarchical_extraction(selected([{'index':2}], [{'index':3}]),
            source_text_sha256='sha256:' + 'a'*64,
            roots=[{'json_text':'{"x":null,"list":[true,5]}','kind':'object','label':'[2]'},
                   {'json_text':'99999999999999999999999999999999999','kind':'integer','label':'[3]'}])


def test_detached_root_provenance_hashes_and_precision_round_trip():
    artifact=make()
    assert artifact['schema']==HIERARCHICAL_EXTRACTION_SCHEMA
    assert artifact['scope']=='detached_unpublished'
    assert artifact['derived_source']['revision']==artifact['content_fingerprint']
    assert artifact['roots'][0]['source_segments']==[{'index':2}]
    assert json.loads(artifact['roots'][0]['json_text'])=={'x':None,'list':[True,5]}
    assert len(artifact['roots'][1]['json_text'])>16
    assert json.loads(artifact['roots'][1]['json_text'])==99999999999999999999999999999999999
    assert artifact==validate_hierarchical_extraction(json.loads(json.dumps(artifact)),expected_selection=selected([{'index':2}], [{'index':3}]))
    altered=validate_hierarchical_extraction(artifact)
    altered['roots'][0]['source_segments'][0]['index']=88
    assert artifact['roots'][0]['source_segments'][0]['index']==2


def test_tampered_payload_selection_hash_and_derivation_rejected():
    artifact=make()
    cases=[]
    for path,change in [(('roots',0,'json_text'), '{"x":null,"list":[false,5]}'),
                        (('roots',1,'kind'), 'string'),
                        (('roots',0,'extracted_root_id'), 'forged'),
                        (('source_text_sha256',), 'sha256:'+'b'*64),
                        (('derived_source','revision'), 'other'),
                        (('roots',0,'source_node_id'), 'forged'),
                        (('selection','source','revision'), 'changed')]:
        doc=deepcopy(artifact);cursor=doc
        for step in path[:-1]:cursor=cursor[step]
        cursor[path[-1]]=change
        cases.append(doc)
    for item in cases:
        with pytest.raises(HierarchicalMatrixContractError):validate_hierarchical_extraction(item)
    with pytest.raises(HierarchicalMatrixContractError,match='different selection'):
        validate_hierarchical_extraction(artifact,expected_selection=selected([{'index':0}],[{'index':3}]))


def test_reject_invalid_json_and_number_or_kind_corruption():
    for value,kind in [('NaN','number'),('{"a":1,"a":2}','object'),
                       ('1e999','number'),('null','string'),('not json','string')]:
        with pytest.raises(HierarchicalMatrixContractError):
            make_hierarchical_extraction(selected([]),source_text_sha256='sha256:'+'f'*64,
                                         roots=[{'json_text':value,'kind':kind,'label':'root'}])
    with pytest.raises(HierarchicalMatrixContractError,match='root'):
        make_hierarchical_extraction(selected([]),source_text_sha256='sha256:'+'f'*64,roots=[])
