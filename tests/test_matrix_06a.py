"""Titles are data, not identifiers; preserve complete hierarchy paths."""
from copy import deepcopy
import csv
from io import StringIO

import pytest
from pah_shared import (TableContractError, validate_snapshot, matrix_workbench_preview,
                        matrix_workbench_export, MATRIX_NULL_ENCODING_SCHEMA,
                        decode_matrix_delimited_records)
from test_matrix_transform import fixture, duration


def test_long_path_title_survives_transform_profile_and_exchange():
    s = fixture()
    title = '/report/' + 'nested_population/' * 80 + 'measurement'
    s['columns'][0]['title'] = title
    before = deepcopy(s)
    renamed = title + '/renamed'
    derived = title + '/elapsed'
    ops = [dict(op='rename_column', column_id=s['columns'][0]['id'], title=renamed), duration(title=derived)]
    p = matrix_workbench_preview(s, dict(source=s['source'], operations=ops, page=0, page_size=2))
    ids = ['elapsed', s['columns'][0]['id']]
    assert {c['title'] for c in p['profile']['columns']} >= {renamed, derived}
    result = matrix_workbench_export(s, dict(source=s['source'], working_source=p['working_source'],
        operations=ops, column_ids=ids, row_ids=None, format='csv'), value_encoding=MATRIX_NULL_ENCODING_SCHEMA)
    decoded = decode_matrix_delimited_records(csv.reader(StringIO(result['text'], newline='')), result['manifest'])
    assert [c['title'] for c in decoded['columns']] == [derived, renamed]
    assert [c['id'] for c in decoded['columns']] == ids
    assert [r['id'] for r in decoded['rows']] == [r['id'] for r in s['rows']]
    assert s == before


@pytest.mark.parametrize('title', ['', '   ', 'bad\0title'])
def test_invalid_titles_still_rejected(title):
    s = fixture(); s['columns'][0]['title'] = title
    with pytest.raises(TableContractError): validate_snapshot(s)


def test_identifier_validation_is_not_relaxed():
    s = fixture(); s['columns'][0]['id'] = 'x' * 257
    with pytest.raises(TableContractError): validate_snapshot(s)
    s = fixture()
    with pytest.raises(TableContractError): matrix_workbench_preview(s, dict(source=s['source'],
        operations=[duration(column_id='x'*257)], page=0, page_size=2))
