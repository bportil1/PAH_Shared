from pathlib import Path
from pah_shared import static_asset, validate_snapshot, select_view, TableContractError
import pytest


def test_all_runtime_assets_are_packaged():
    for asset in ['table_view.mjs','table_component.mjs','table_exports.mjs','table.css']:
        assert static_asset(asset).read_bytes()


def test_display_values_follow_same_view_contract():
    s = {'schema_version':'1.0','source':{'owner':'test','artifact_id':'a','revision':'r'},
         'columns':[{'id':'n','title':'Score','kind':'number'}],
         'rows':[{'id':'1','values':{'n':0.1},'display_values':{'n':'0.1000'}}]}
    assert select_view(s,scope='all_matching')['rows'][0]['display_values']['n']=='0.1000'
    s['rows'][0]['display_values']={'bad':'x'}
    with pytest.raises(TableContractError):validate_snapshot(s)
