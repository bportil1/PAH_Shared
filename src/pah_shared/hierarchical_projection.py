"""HDM-08: explicit, detached, non-destructive hierarchical child projections.

A projection is a revision-bound recipe over an HDM-06 extraction, not a
mutation of that extraction or an implicit table-v1 conversion. Selected
fields preserve their typed nested values and chosen output column order.
"""
from __future__ import annotations

from hashlib import sha256
import json
from typing import Any, Mapping

from .hierarchical_matrix import HierarchicalMatrixContractError
from .hierarchical_extraction import validate_hierarchical_extraction
from .hierarchical_child_matrix import (
    HIERARCHICAL_CHILD_MATRIX_SCHEMA, _binding, _fields, _row_id,
    _column_id, _kind, _render,
)

HIERARCHICAL_PROJECTION_PLAN_SCHEMA = 'pah-shared.hierarchical-projection-plan@1'


def _fail(message: str) -> None:
    raise HierarchicalMatrixContractError(message)


def _digest(value: Any) -> str:
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=True,
                             separators=(',', ':'), allow_nan=False).encode('utf-8')).hexdigest()


def _typed_segment(segment: Any) -> bool:
    return (type(segment) is dict and len(segment) == 1 and
            (('index' in segment and type(segment['index']) is int and segment['index'] >= 0)
             or ('key' in segment and type(segment['key']) is str and '\x00' not in segment['key'])))


def _prepare(artifact: Mapping[str, Any], plan: Mapping[str, Any]):
    verified = validate_hierarchical_extraction(artifact)
    if not isinstance(plan, Mapping) or set(plan) != {
        'schema', 'extraction_artifact_id', 'extraction_fingerprint', 'roots', 'columns'
    } or plan.get('schema') != HIERARCHICAL_PROJECTION_PLAN_SCHEMA:
        _fail('Hierarchical projection plan has an invalid schema')
    if (plan['extraction_artifact_id'] != verified['artifact_id'] or
            plan['extraction_fingerprint'] != verified['content_fingerprint']):
        _fail('Projection plan is stale or bound to a different extraction')
    roots = plan['roots']
    columns = plan['columns']
    if not isinstance(roots, list) or not roots:
        _fail('Projection requires at least one selected extraction root')
    if (not isinstance(columns, list) or not columns or
        any(type(c) is not str or '\x00' in c for c in columns) or
        len(set(columns)) != len(columns)):
        _fail('Projection columns must be unique, ordered property names')
    prepared = []
    root_indexes = set()
    schemas = []
    for selection in roots:
        if not isinstance(selection, Mapping) or set(selection) != {'root_index', 'row_segments'}:
            _fail('Projection roots must specify root_index and row_segments')
        root_index, chosen = selection['root_index'], selection['row_segments']
        if type(root_index) is not int or root_index in root_indexes:
            _fail('Root indexes must be distinct nonnegative integers')
        root_indexes.add(root_index)
        _, entry, records, projection, _, _, _ = _binding(verified, root_index)
        schema = frozenset(_fields(records))
        schemas.append(schema)
        if chosen is not None:
            if not isinstance(chosen, list) or any(not _typed_segment(s) for s in chosen):
                _fail('Selected rows must be an ordered list of typed row segments or null for all rows')
            source_rows = {_digest(segment): record for _, segment, record in records}
            seen_rows = set()
            ordered_records = []
            for segment in chosen:
                identity = _digest(segment)
                if identity in seen_rows or identity not in source_rows:
                    _fail('Selected row is duplicated or does not exist in the extracted root')
                seen_rows.add(identity)
                ordered_records.append((segment, source_rows[identity]))
        else:
            ordered_records = [(segment, record) for _, segment, record in records]
        prepared.append((root_index, entry, projection, schema, ordered_records))
    if len(schemas) > 1 and any(schema != schemas[0] for schema in schemas[1:]):
        _fail('Incompatible root schemas; project these roots as separate matrices')
    available = set().union(*schemas)
    if any(field not in available for field in columns):
        _fail('Projection references a field absent from every selected root')
    # Copy the caller plan through JSON to prevent future mutation and to reject
    # non-JSON input such as custom mappings or non-finite numeric values.
    try:
        canonical = json.loads(json.dumps(dict(plan), allow_nan=False))
    except (TypeError, ValueError) as exc:
        _fail(f'Projection plan is not portable JSON: {exc}')
    projection_id = 'hdm-projection:' + _digest(canonical)
    matrix_id = 'hdm-projected-matrix:' + _digest([verified['artifact_id'], projection_id])
    source = {'owner': 'pah_shared.hdm_projection', 'artifact_id': matrix_id,
              'revision': 'sha256:' + _digest([verified['content_fingerprint'], canonical])}
    return verified, canonical, prepared, matrix_id, source


def validate_hierarchical_projection_plan(artifact: Mapping, plan: Mapping) -> dict:
    """Validate an explicit recipe and return a detached, canonical copy."""
    _, canonical, _, _, _ = _prepare(artifact, plan)
    return canonical


def make_hierarchical_projected_child_matrix(
    extraction: Mapping, plan: Mapping, *, offset: int = 0, limit: int | None = None,
) -> dict:
    """Page or fully materialize an ordered sparse projection without writes."""
    artifact, canonical, roots, matrix_id, source = _prepare(extraction, plan)
    if type(offset) is not int or offset < 0:
        _fail('Projection offset must be a nonnegative integer')
    if limit is not None and (type(limit) is not int or limit <= 0):
        _fail('Projection page limit must be a positive integer')
    if limit is None and offset != 0:
        _fail('Complete projection materialization must start at row zero')
    all_rows = [(i, entry, projection, segment, record)
                for i, entry, projection, _, rows in roots for segment, record in rows]
    if offset > len(all_rows):
        _fail('Projection offset exceeds selected rows')
    columns = [{'id': _column_id(matrix_id, field), 'key': field,
                'title': field if field else '(empty key)'} for field in canonical['columns']]
    window = all_rows[offset:offset + limit] if limit is not None else all_rows
    output_rows = []
    for root_index, entry, projection, segment, record in window:
        row_id = _row_id(matrix_id, {'root_index': root_index, 'segment': segment})
        cells = {}
        for column in columns:
            key = column['key']
            if key not in record:
                cells[column['id']] = {'state': 'absent'}
                continue
            value = record[key]
            path = [segment, {'key': key}]
            cell = {'state': 'present', 'kind': _kind(value),
                    'json_text': _render(value), 'segments': path}
            if isinstance(value, (dict, list)):
                cell['structured_ref'] = {
                    'source': source, 'matrix_id': matrix_id,
                    'row_id': row_id, 'column_id': column['id'],
                    'root_index': root_index, 'segments': path}
            cells[column['id']] = cell
        original = entry['source_segments'] + ([] if projection == 'single_record' else [segment])
        output_rows.append({'id': row_id, 'label': str(segment.get('index', segment.get('key'))),
                            'root_index': root_index, 'segment': segment,
                            'original_segments': original, 'cells': cells})
    end = offset + len(output_rows)
    provenance = {'extraction_artifact_id': artifact['artifact_id'],
                  'extraction_fingerprint': artifact['content_fingerprint'],
                  'original_source': artifact['source'], 'original_matrix_id': artifact['matrix_id'],
                  'original_cell': artifact['cell'], 'projection_plan': canonical,
                  'selected_fields': list(canonical['columns'])}
    return {'schema': HIERARCHICAL_CHILD_MATRIX_SCHEMA,
            'scope': 'temporary_complete' if limit is None else 'read_only_window',
            'source': source, 'matrix_id': matrix_id,
            'projection': 'explicit_subtree_projection',
            'provenance': provenance, 'columns': columns,
            'rows': output_rows, 'row_count': len(all_rows),
            'offset': offset, 'next_offset': end if end < len(all_rows) else None,
            'registered': False}


def locate_hierarchical_projected_cell(
    extraction: Mapping, plan: Mapping, *, root_index: int, segment: dict,
    column_key: str, row_id: str, column_id: str, expected_source: Mapping,
) -> dict:
    """Owner re-resolves a projected cell from the integrity-checked extraction."""
    artifact, canonical, roots, matrix_id, source = _prepare(extraction, plan)
    if not isinstance(expected_source, Mapping) or dict(expected_source) != source:
        _fail('Projection source/revision is stale or foreign')
    if column_key not in canonical['columns'] or not _typed_segment(segment):
        _fail('Projected cell row or column does not exist')
    if (row_id != _row_id(matrix_id, {'root_index': root_index, 'segment': segment}) or
            column_id != _column_id(matrix_id, column_key)):
        _fail('Projected row/column identities do not match')
    for index, entry, projection, _, rows in roots:
        if index != root_index:
            continue
        for selected_segment, record in rows:
            if selected_segment == segment:
                if column_key not in record:
                    _fail('Cannot inspect an absent projected cell')
                original_segments = entry['source_segments'] + ([] if projection == 'single_record' else [segment]) + [{'key': column_key}]
                return {'source': source, 'matrix_id': matrix_id, 'row_id': row_id,
                        'column_id': column_id, 'kind': _kind(record[column_key]),
                        'json_text': _render(record[column_key]), 'segments': [segment, {'key': column_key}],
                        'original_segments': original_segments,
                        'original_source': artifact['source']}
    _fail('Projected row identity does not exist')


__all__ = ['HIERARCHICAL_PROJECTION_PLAN_SCHEMA',
           'validate_hierarchical_projection_plan',
           'make_hierarchical_projected_child_matrix', 'locate_hierarchical_projected_cell']
