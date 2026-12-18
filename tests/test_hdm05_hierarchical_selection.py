"""HDM-05: owner-neutral selection plan gates, no filesystem/network use."""
from copy import deepcopy
import pytest
from pah_shared import (
    HIERARCHICAL_SELECTION_SCHEMA, HierarchicalMatrixContractError,
    validate_hierarchical_selection, canonical_selection_paths,
)

SOURCE = {'owner':'ml_lab','artifact_id':'dataset-A','revision':'r1'}

def recipe(*paths):
    return {'schema':HIERARCHICAL_SELECTION_SCHEMA,'source':SOURCE,'matrix_id':'matrix-A',
            'cell':{'row_id':'row-A','column_id':'payload'}, 'mode':'complete_subtree',
            'roots':[{'node_id':f'node-{i}', 'segments':list(path)} for i,path in enumerate(paths)]}


def test_root_whole_cell_and_ordered_sibling_roots():
    doc=recipe(())
    assert canonical_selection_paths(doc) == ((),)
    siblings=recipe(({'index':3},), ({'index':0},), ({'index':2},{'key':'attribute6'}))
    assert canonical_selection_paths(siblings) == ((('index',3),),(('index',0),),(('index',2),('key','attribute6')))
    detached=validate_hierarchical_selection(siblings,expected_source=SOURCE,expected_matrix_id='matrix-A',
                          expected_cell={'row_id':'row-A','column_id':'payload'})
    detached['roots'][0]['segments'][0]['index']=20
    assert siblings['roots'][0]['segments'][0]['index']==3


def test_duplicate_ancestor_and_descendant_are_rejected():
    for paths in [((),({'index':2},)), (({'index':2},),({'index':2},{'key':'attribute6'})),
                  (({'index':2},),({'index':2},))]:
        with pytest.raises(HierarchicalMatrixContractError,match='overlap'):
            validate_hierarchical_selection(recipe(*paths))
    bad=recipe(({'index':2},),({'index':3},))
    bad['roots'][1]['node_id']=bad['roots'][0]['node_id']
    with pytest.raises(HierarchicalMatrixContractError,match='Duplicate selected node'):
        validate_hierarchical_selection(bad)


def test_identity_and_stale_source_bail_out():
    base=recipe(({'index':2},))
    for changes in ({'revision':'r2'},{'artifact_id':'dataset-B'},{'owner':'another'}):
        with pytest.raises(HierarchicalMatrixContractError,match='stale or foreign'):
            validate_hierarchical_selection(base,expected_source={**SOURCE,**changes})
    with pytest.raises(HierarchicalMatrixContractError,match='matrix'):
        validate_hierarchical_selection(base,expected_matrix_id='matrix-B')
    with pytest.raises(HierarchicalMatrixContractError,match='cell'):
        validate_hierarchical_selection(base,expected_cell={'row_id':'row-B','column_id':'payload'})


def test_invalid_recipe_never_coerces_types_or_repairs_paths():
    good=recipe(({'key':''},{'key':'a/b~c'}))
    assert canonical_selection_paths(good)==((('key',''),('key','a/b~c')),)
    for path in [[{'index':True}],[{'index':-1}],[{'index':2**53}],[{'key':'nul\x00'}],
                 [{'key':12}],[{'key':'x','index':0}],[{'pointer':'/0'}]]:
        doc=recipe(tuple(path))
        with pytest.raises(HierarchicalMatrixContractError):validate_hierarchical_selection(doc)
    for replacement in ([], 'yes', 17):
        doc=recipe(({'index':1},));doc['roots']=replacement
        with pytest.raises(HierarchicalMatrixContractError):validate_hierarchical_selection(doc)
    for field,value in [('mode','projection'),('schema','wrong'),('matrix_id','')]:
        doc=recipe(({'index':1},));doc[field]=value
        with pytest.raises(HierarchicalMatrixContractError):validate_hierarchical_selection(doc)
    doc=recipe(({'index':1},));doc['path']='/1'
    with pytest.raises(HierarchicalMatrixContractError):validate_hierarchical_selection(doc)
