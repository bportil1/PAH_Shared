"""HDM-07: lossless, temporary child DataMatrix projections from detached subtrees.

A hierarchical child DataMatrix is NOT a table-v1 scalar snapshot: cells retain
explicit presence/type, raw JSON number lexemes, and owner-bound nested paths.
Window projections are only previews; complete materialization is explicit and
in-memory. The caller owns publication and persistence (HDM-09).
"""
from __future__ import annotations

from hashlib import sha256
import json
from typing import Any, Mapping

from .hierarchical_extraction import validate_hierarchical_extraction
from .hierarchical_matrix import HierarchicalMatrixContractError

HIERARCHICAL_CHILD_MATRIX_SCHEMA = 'pah-shared.hierarchical-child-datamatrix@1'


class _Number:
    __slots__ = ('text', 'kind')
    def __init__(self, text: str, kind: str):
        self.text, self.kind = text, kind


def _fail(message: str):
    raise HierarchicalMatrixContractError(message)


def _parse(text: str):
    # The extraction validator already verified full strict JSON; this pass
    # deliberately does not coerce numeric lexemes to binary floating point.
    return json.loads(text, parse_int=lambda x: _Number(x, 'integer'),
                      parse_float=lambda x: _Number(x, 'number'))


def _render(value: Any) -> str:
    """Iterative JSON serializer retaining arbitrary precision numeric lexemes."""
    chunks = []
    tasks = [('value', value)]
    while tasks:
        action, item = tasks.pop()
        if action == 'text':
            chunks.append(item)
        elif isinstance(item, _Number):
            chunks.append(item.text)
        elif isinstance(item, dict):
            tasks.append(('text', '}'))
            entries = list(item.items())
            for i in range(len(entries) - 1, -1, -1):
                key, sub = entries[i]
                tasks.extend([('value', sub), ('text', ':'),
                              ('text', json.dumps(key, ensure_ascii=True))])
                if i:
                    tasks.append(('text', ','))
            tasks.append(('text', '{'))
        elif isinstance(item, list):
            tasks.append(('text', ']'))
            for i in range(len(item) - 1, -1, -1):
                tasks.append(('value', item[i]))
                if i:
                    tasks.append(('text', ','))
            tasks.append(('text', '['))
        else:
            chunks.append(json.dumps(item, ensure_ascii=True, allow_nan=False))
    return ''.join(chunks)


def _kind(value: Any) -> str:
    if isinstance(value, dict): return 'object'
    if isinstance(value, list): return 'array'
    if isinstance(value, _Number): return value.kind
    if value is None: return 'null'
    if type(value) is bool: return 'boolean'
    if type(value) is str: return 'string'
    _fail('Unsupported JSON child value')


def _digest(*parts: Any) -> str:
    raw = json.dumps(parts, ensure_ascii=True, separators=(',', ':'), sort_keys=True)
    return sha256(raw.encode('utf-8')).hexdigest()


def _binding(extraction: Mapping, root_index: int):
    artifact = validate_hierarchical_extraction(extraction)
    if type(root_index) is not int or not (0 <= root_index < len(artifact['roots'])):
        _fail('Child DataMatrix root_index is invalid')
    entry = artifact['roots'][root_index]
    root = _parse(entry['json_text'])
    if isinstance(root, list):
        if any(not isinstance(item, dict) for item in root):
            _fail('An array must contain only record objects to project a child DataMatrix')
        projection = 'array_records'
        records = [(i, {'index': i}, item) for i, item in enumerate(root)]
    elif isinstance(root, dict):
        # An object with record-valued properties is a keyed record collection;
        # other objects are one-record matrices (including an empty object).
        if root and all(isinstance(value, dict) for value in root.values()):
            projection = 'object_records'
            records = [(key, {'key': key}, item) for key, item in root.items()]
        else:
            projection = 'single_record'
            records = [(0, {'index': 0}, root)]
    else:
        _fail('Only object records or collections of object records have a child DataMatrix')
    matrix_id = 'hdm-child:' + _digest(artifact['artifact_id'], root_index, entry['extracted_root_id'])
    source = {'owner': 'pah_shared.hdm_child_matrix', 'artifact_id': matrix_id,
              'revision': 'sha256:' + _digest(artifact['content_fingerprint'], matrix_id)}
    provenance = {'extraction_artifact_id': artifact['artifact_id'],
                  'extraction_fingerprint': artifact['content_fingerprint'],
                  'extracted_root_id': entry['extracted_root_id'],
                  'root_index': root_index, 'original_source': artifact['source'],
                  'original_matrix_id': artifact['matrix_id'],
                  'original_cell': artifact['cell'],
                  'original_root_segments': entry['source_segments'],
                  'original_root_node_id': entry['source_node_id']}
    return artifact, entry, records, projection, matrix_id, source, provenance


def _row_id(matrix_id: str, segment: dict) -> str:
    return 'hdm-row:' + _digest(matrix_id, segment)


def _column_id(matrix_id: str, key: str) -> str:
    return 'hdm-col:' + _digest(matrix_id, key)


def _fields(records):
    seen = set()
    for _, _, record in records:
        for key in record:
            if not isinstance(key, str) or '\x00' in key:
                _fail('Child property names must be text without NUL')
            if key not in seen:
                seen.add(key)
                yield key


def make_hierarchical_child_matrix(
    extraction: Mapping[str, Any], *, root_index: int,
    offset: int = 0, limit: int | None = None,
) -> dict:
    """Project selected extracted root into an independent hierarchical matrix.

    ``limit=None`` is an *explicit* complete in-memory materialization. The
    offset/limit form is a read-only window with a full source-wide schema union.
    Never reinterpret either as a scalar table-v1 snapshot.
    """
    artifact, entry, records, projection, matrix_id, source, provenance = _binding(extraction, root_index)
    if type(offset) is not int or offset < 0 or offset > len(records):
        _fail('Child matrix row offset is outside the collection')
    if limit is not None and (type(limit) is not int or limit <= 0):
        _fail('Child matrix window limit must be a positive integer')
    if limit is None and offset != 0:
        _fail('Complete child matrix materialization must start at row zero')
    keys = list(_fields(records))
    columns = [{'id': _column_id(matrix_id, key), 'key': key,
                'title': key if key else '(empty key)'} for key in keys]
    subset = records[offset:offset + limit] if limit is not None else records
    rows = []
    for _, segment, record in subset:
        rid = _row_id(matrix_id, segment)
        values = {}
        for column in columns:
            key, cid = column['key'], column['id']
            if key not in record:
                values[cid] = {'state': 'absent'}
                continue
            value = record[key]
            segments = [segment, {'key': key}]
            cell = {'state': 'present', 'kind': _kind(value),
                    'json_text': _render(value), 'segments': segments}
            if isinstance(value, (list, dict)):
                cell['structured_ref'] = {'source': source, 'matrix_id': matrix_id,
                                          'row_id': rid, 'column_id': cid,
                                          'root_index': root_index, 'segments': segments}
            values[cid] = cell
        rows.append({'id': rid, 'label': str(segment['index']) if 'index' in segment else segment['key'],
                     'segment': segment, 'original_segments': entry['source_segments'] + ([] if projection == 'single_record' else [segment]),
                     'cells': values})
    next_offset = offset + len(rows) if offset + len(rows) < len(records) else None
    return {'schema': HIERARCHICAL_CHILD_MATRIX_SCHEMA,
            'scope': 'temporary_complete' if limit is None else 'read_only_window',
            'source': source, 'matrix_id': matrix_id, 'projection': projection,
            'provenance': provenance, 'columns': columns, 'rows': rows,
            'row_count': len(records), 'offset': offset,
            'next_offset': next_offset, 'registered': False}


def locate_hierarchical_child_cell(
    extraction: Mapping[str, Any], *, root_index: int,
    segment: dict, column_key: str, row_id: str, column_id: str,
    expected_source: Mapping[str, Any],
) -> dict:
    """Re-resolve one child value from the verified extraction, never client data."""
    artifact, entry, records, projection, matrix_id, source, _ = _binding(extraction, root_index)
    if not isinstance(expected_source, Mapping) or dict(expected_source) != source:
        _fail('Child DataMatrix source/revision is stale or foreign')
    if not isinstance(segment, dict) or len(segment) != 1 or not isinstance(column_key, str):
        _fail('A typed child row segment and property key are required')
    if segment not in [item[1] for item in records]:
        _fail('Selected child row does not exist')
    if row_id != _row_id(matrix_id, segment) or column_id != _column_id(matrix_id, column_key):
        _fail('Child row or column identity does not match the source')
    record = next(record for _, seg, record in records if seg == segment)
    if column_key not in record:
        _fail('Cannot inspect an absent child matrix cell')
    if column_key not in list(_fields(records)):
        _fail('Child matrix column does not exist')
    value = record[column_key]
    segments = [segment, {'key': column_key}]
    original_segments = entry['source_segments'] + ([] if projection == 'single_record' else [segment]) + [{'key': column_key}]
    return {'source': source, 'matrix_id': matrix_id,
            'row_id': row_id, 'column_id': column_id, 'kind': _kind(value),
            'json_text': _render(value), 'segments': segments,
            'original_segments': original_segments,
            'original_source': artifact['source']}


__all__ = ['HIERARCHICAL_CHILD_MATRIX_SCHEMA', 'make_hierarchical_child_matrix',
           'locate_hierarchical_child_cell']
