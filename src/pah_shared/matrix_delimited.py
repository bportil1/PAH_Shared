"""Opt-in scalar encoding for delimited matrix exchange.

The text stream alone represents missing values as null. The export manifest
retains absent versus explicit null positions and the stable column/row IDs.
Ordinary CSV/TSV is never implicitly decoded with this contract.
"""
from __future__ import annotations

from copy import deepcopy
from typing import Iterable

from .table_view import TableContractError, _cell, _text, validate_snapshot

MATRIX_EXPORT_SCHEMA = 'pah-shared.matrix-delimited-export@1'
MATRIX_NULL_ENCODING_SCHEMA = 'pah-shared.matrix-null-delimited@1'
NULL_TOKEN = r'\N'
EMPTY_TOKEN = r'\E'
ESCAPE = '\\'


def matrix_null_encoding() -> dict:
    return {'schema': MATRIX_NULL_ENCODING_SCHEMA, 'null_token': NULL_TOKEN,
            'empty_string_token': EMPTY_TOKEN, 'escape_prefix': ESCAPE}


def encode_matrix_value(value) -> str:
    if value is None:
        return NULL_TOKEN
    text = _text(value)
    if text == '':
        return EMPTY_TOKEN
    return ESCAPE + text if text.startswith(ESCAPE) else text


def _decode_scalar(text: str, kind: str):
    if not isinstance(text, str):
        raise TableContractError('Encoded matrix cell must be text')
    if text == NULL_TOKEN:
        return None
    if text == EMPTY_TOKEN:
        value = ''
    elif text.startswith(ESCAPE + ESCAPE):
        value = text[1:]
    elif not text or text.startswith(ESCAPE):
        raise TableContractError('Noncanonical encoded matrix cell')
    else:
        value = text
    try:
        if kind == 'integer':
            value = int(value)
        elif kind == 'number':
            # Preserve integer-valued cells stored in number columns, too.
            value = int(value) if value.lstrip('-').isascii() and value.lstrip('-').isdigit() else float(value)
        elif kind == 'boolean':
            if value not in ('true', 'false'):
                raise ValueError('invalid boolean')
            value = value == 'true'
        _cell(value, kind, 'decoded matrix cell')
    except (ValueError, OverflowError) as exc:
        raise TableContractError('Encoded matrix cell does not match its column kind') from exc
    if encode_matrix_value(value) != text:
        raise TableContractError('Noncanonical encoded matrix cell')
    return value


def _positions(items, row_count: int, column_count: int) -> set[tuple[int, int]]:
    if not isinstance(items, list):
        raise TableContractError('Invalid matrix missing positions')
    positions = set()
    for item in items:
        if (not isinstance(item, list) or len(item) != 2
                or any(type(v) is not int for v in item)
                or not 0 <= item[0] < row_count or not 0 <= item[1] < column_count
                or tuple(item) in positions):
            raise TableContractError('Invalid or duplicate matrix missing position')
        positions.add(tuple(item))
    return positions


def decode_matrix_delimited_records(records: Iterable[list[str]], manifest: dict) -> dict:
    """Decode parsed records of an explicitly encoded export, including its header.

    The owner verifies the text checksum before parsing. Parsing/reading and
    persistence belong to the owner; this function performs no filesystem I/O.
    Manifest provenance is carried as supplied, not authenticated or replayed.
    """
    if not isinstance(manifest, dict) or manifest.get('schema') != MATRIX_EXPORT_SCHEMA:
        raise TableContractError('Unsupported matrix export manifest')
    if manifest.get('null_encoding') != matrix_null_encoding():
        raise TableContractError('Explicit matrix null encoding is required')
    columns, row_ids = manifest.get('columns'), manifest.get('row_ids')
    if not isinstance(columns, list) or not isinstance(row_ids, list):
        raise TableContractError('Invalid matrix export identities')
    # Reuse the table contract for ID uniqueness, column metadata and storage kinds.
    shape = validate_snapshot({'schema_version': '1.0', 'data_scope': 'complete',
                               'source': {'owner': 'exchange', 'artifact_id': 'validation', 'revision': 'validation'},
                               'columns': columns, 'rows': [{'id': rid, 'values': {}} for rid in row_ids]})
    columns = shape['columns']
    titles = [c['title'] for c in columns]
    if len(titles) != len(set(titles)):
        raise TableContractError('Duplicate matrix export column titles')
    missing = manifest.get('missing_cells')
    if (not isinstance(missing, dict) or set(missing) != {'index_base', 'absent', 'null'}
            or type(missing['index_base']) is not int or missing['index_base'] != 0):
        raise TableContractError('Invalid matrix missing-cell manifest')
    absent = _positions(missing['absent'], len(row_ids), len(columns))
    null = _positions(missing['null'], len(row_ids), len(columns))
    if absent & null:
        raise TableContractError('Overlapping matrix missing positions')
    records = iter(records)
    end = object()
    if next(records, end) != titles:
        raise TableContractError('Matrix export header differs from manifest')
    rows = []
    for i, rid in enumerate(row_ids):
        record = next(records, end)
        if not isinstance(record, list) or len(record) != len(columns):
            raise TableContractError('Matrix export row width or count differs from manifest')
        values = {}
        for j, (column, text) in enumerate(zip(columns, record)):
            pos = (i, j)
            value = _decode_scalar(text, column['kind'])
            if (value is None) != (pos in absent or pos in null):
                raise TableContractError('Matrix null token disagrees with missing-cell manifest')
            if pos not in absent:
                values[column['id']] = value
        rows.append({'id': rid, 'values': values})
    if next(records, end) is not end:
        raise TableContractError('Matrix export row count differs from manifest')
    return {'columns': columns, 'rows': rows, 'provenance': deepcopy(manifest.get('provenance'))}
