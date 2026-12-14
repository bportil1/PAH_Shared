import copy
import csv
from io import StringIO

import pytest

from pah_shared import (MATRIX_NULL_ENCODING_SCHEMA, TableContractError,
                        decode_matrix_delimited_records, matrix_workbench_export,
                        matrix_workbench_preview)


def fixture():
    values = [None, '', r'\N', r'\E', r'\folder', 'a,"b"\n\télan', 'NA', '=literal']
    rows = [{'id': f'r{i}', 'values': {'txt': value, 'int': i, 'num': i + 0.25,
                                     'bool': i % 2 == 0}} for i, value in enumerate(values)]
    rows.append({'id': 'absent', 'values': {'int': 0, 'num': -0.0, 'bool': False}})
    rows.append({'id': 'numeric-int', 'values': {'txt': 'x', 'num': 1}})
    return {'schema_version': '1.0', 'source': {'owner': 'fixture', 'artifact_id': 'a', 'revision': '1'},
            'columns': [{'id': cid, 'title': title, 'kind': kind} for cid, title, kind in
                        [('txt', 'Text', 'text'), ('int', 'Count', 'integer'),
                         ('num', 'Measure', 'number'), ('bool', 'Flag', 'boolean')]],
            'rows': rows, 'capabilities': {'select': True, 'export': True, 'transform': True}}


def export(s=None, fmt='csv', encoding=MATRIX_NULL_ENCODING_SCHEMA):
    s = fixture() if s is None else s
    p = matrix_workbench_preview(s, {'source': s['source'], 'operations': [], 'page': 0, 'page_size': 1})
    request = {'source': s['source'], 'working_source': p['working_source'], 'operations': [],
               'column_ids': ['bool', 'txt', 'num', 'int'], 'row_ids': None, 'format': fmt}
    return matrix_workbench_export(s, request, value_encoding=encoding)


def records(payload):
    return list(csv.reader(StringIO(payload['text'], newline=''),
                           delimiter=',' if payload['manifest']['format'] == 'csv' else '\t'))


@pytest.mark.parametrize('fmt', ['csv', 'tsv'])
def test_roundtrip_all_rows_and_exact_types(fmt):
    s = fixture(); before = copy.deepcopy(s)
    result = export(s, fmt)
    raw = records(result)
    assert [row[1] for row in raw[1:6]] == [r'\N', r'\E', r'\\N', r'\\E', r'\\folder']
    decoded = decode_matrix_delimited_records(raw, result['manifest'])
    assert [c['id'] for c in decoded['columns']] == ['bool', 'txt', 'num', 'int']
    assert decoded['rows'] == s['rows']
    assert type(decoded['rows'][-1]['values']['num']) is int
    assert repr(decoded['rows'][-2]['values']['num']) == '-0.0'
    assert s == before
    assert decoded['provenance'] == result['manifest']['provenance']
    decoded['columns'][0]['title'] = 'changed'
    assert result['manifest']['columns'][0]['title'] == 'Flag'


def test_legacy_export_unchanged_and_not_implicitly_decoded():
    payload = export(encoding=None)
    assert 'null_encoding' not in payload['manifest']
    assert [row[1] for row in records(payload)[1:5]] == ['', '', r'\N', r'\E']
    with pytest.raises(TableContractError, match='Explicit'):
        decode_matrix_delimited_records(records(payload), payload['manifest'])
    with pytest.raises(TableContractError, match='Unsupported'):
        export(encoding='unknown')


@pytest.mark.parametrize('mutate', [
    lambda m: m['missing_cells']['absent'].append([0, 1]),
    lambda m: m['missing_cells']['null'].append([0, 1]),
    lambda m: m['missing_cells']['null'].append([False, 1]),
    lambda m: m['missing_cells']['null'].append([1000, 0]),
    lambda m: m['missing_cells']['null'].remove([0, 1]),
    lambda m: m['row_ids'].__setitem__(1, m['row_ids'][0]),
    lambda m: m['columns'][0].update(kind='unsupported'),
    lambda m: m['null_encoding'].update(null_token='missing'),
    lambda m: m['missing_cells'].update(index_base=True),
])
def test_reject_inconsistent_manifest(mutate):
    p = export(); mutate(p['manifest'])
    with pytest.raises(TableContractError):
        decode_matrix_delimited_records(records(p), p['manifest'])


@pytest.mark.parametrize('mutate', [
    lambda rows: rows[0].reverse(),
    lambda rows: rows.pop(),
    lambda rows: rows.append(rows[-1]),
    lambda rows: rows[1].pop(),
    lambda rows: rows[1].__setitem__(1, 'not missing'),
    lambda rows: rows[2].__setitem__(1, ''),
    lambda rows: rows[2].__setitem__(1, r'\unescaped'),
    lambda rows: rows[2].__setitem__(0, 'True'),
    lambda rows: rows[2].__setitem__(2, 'NaN'),
    lambda rows: rows[2].__setitem__(3, '1.0'),
])
def test_reject_malformed_records(mutate):
    p = export(); rows = records(p); mutate(rows)
    with pytest.raises(TableContractError):
        decode_matrix_delimited_records(rows, p['manifest'])


def test_empty_matrix():
    s = fixture(); s['rows'] = []
    p = export(s)
    assert decode_matrix_delimited_records(records(p), p['manifest'])['rows'] == []


def test_encoded_transformed_matrix_and_row_order():
    from test_matrix_transform import fixture as temporal_fixture, duration
    s = temporal_fixture()
    del s['rows'][0]['values']['start']
    s['rows'][1]['values']['end'] = None
    ops = [dict(op='set_cells', edits=[dict(row_id='r3', column_id='candidate', value=r'\E')]), duration()]
    p = matrix_workbench_preview(s, {'source': s['source'], 'operations': ops, 'page': 0, 'page_size': 1})
    req = {'source': s['source'], 'working_source': p['working_source'], 'operations': ops,
           'column_ids': ['elapsed', 'candidate'], 'row_ids': ['r3', 'r2', 'r1'], 'format': 'csv'}
    payload = matrix_workbench_export(s, req, value_encoding=MATRIX_NULL_ENCODING_SCHEMA)
    d = decode_matrix_delimited_records(records(payload), payload['manifest'])
    assert [r['id'] for r in d['rows']] == ['r3', 'r2', 'r1']
    assert d['rows'][0]['values']['elapsed'] == 2.0
    assert d['rows'][0]['values']['candidate'] == r'\E'
    assert d['rows'][1]['values']['elapsed'] is None
    assert 'elapsed' not in d['rows'][2]['values']
    assert d['columns'][0]['unit'] == 'seconds'
    assert d['provenance']['plan']['operations'] == ops
