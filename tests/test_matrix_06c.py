"""Statistical declarations are explicit metadata, not storage coercions."""
import copy
import csv
from io import StringIO
import pytest
from pah_shared import (matrix_workbench_preview, matrix_workbench_export,
                        decode_matrix_delimited_records, MATRIX_NULL_ENCODING_SCHEMA)
from test_matrix_transform import fixture

@pytest.mark.parametrize('kind', ['continuous','discrete','count'])
def test_text_numeric_declaration_preserves_values(kind):
    s=fixture(); before=copy.deepcopy(s)
    for i,row in enumerate(s['rows']): row['values']['candidate']=['0001','2.50','',None][i]
    before=copy.deepcopy(s)
    ops=[dict(op='declare_type',column_id='candidate',statistical_type=kind)]
    p=matrix_workbench_preview(s,dict(source=s['source'],operations=ops,page=0,page_size=2))
    assert p['profile']['columns'][0]['statistical_type']==kind
    assert p['columns'][0]['kind']=='text'
    result=matrix_workbench_export(s,dict(source=s['source'],working_source=p['working_source'],operations=ops,column_ids=['candidate'],row_ids=None,format='tsv'),value_encoding=MATRIX_NULL_ENCODING_SCHEMA)
    decoded=decode_matrix_delimited_records(csv.reader(StringIO(result["text"]),delimiter="\t"),result["manifest"])
    assert decoded['columns'][0]['statistical_type']==kind
    assert [r['values']['candidate'] for r in decoded['rows']]==['0001','2.50','',None]
    assert s==before
