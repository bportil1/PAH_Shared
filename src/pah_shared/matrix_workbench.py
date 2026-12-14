"""Owner-facing preview/finalization for the opt-in matrix workbench.

No file writes, network, or persistence. Owners must resolve the current
complete source for every request (never trust a client-supplied snapshot).
"""
from __future__ import annotations

import csv
from copy import deepcopy
from hashlib import sha256
from io import StringIO

from .matrix_inspector import matrix_column_profile
from .matrix_delimited import (MATRIX_EXPORT_SCHEMA, MATRIX_NULL_ENCODING_SCHEMA,
                               encode_matrix_value, matrix_null_encoding)
from .matrix_transform import (_fields, preview_matrix_transformations,
                               matrix_transformation_plan, extract_transformed_matrix)
from .matrix_working import _complete
from .table_view import TableContractError, _text

MATRIX_WORKBENCH_PREVIEW_SCHEMA = "pah-shared.matrix-workbench-preview@1"


def _source(snapshot, source):
    s = _complete(snapshot)
    if s['source'] != source:
        raise TableContractError('Matrix source identity or revision changed; reopen workbench')
    if not s['capabilities']['select']:
        raise TableContractError('Source does not permit working layout selection')
    # preview_matrix_transformations also enforces transform + export permission.
    return s


def matrix_workbench_preview(snapshot: dict, request: dict, *, profile_builder=None) -> dict:
    """Replay all operations, profile all rows, return only the requested display page.

    An optional trusted owner callback can add scientific type suggestions to
    the complete transformed snapshot; it is never supplied by the browser.
    """
    _fields(request, ('source', 'operations', 'page', 'page_size'), 'workbench preview request')
    s = _source(snapshot, request['source'])
    page, size = request['page'], request['page_size']
    if type(page) is not int or page < 0 or type(size) is not int or size < 1:
        raise TableContractError('Invalid workbench display page')
    p = preview_matrix_transformations(s, request['operations'])
    w = p['snapshot']
    total = len(w['rows'])
    pages = max(1, (total + size - 1) // size)
    if page >= pages:
        raise TableContractError('Workbench display page out of range')
    return {'schema': MATRIX_WORKBENCH_PREVIEW_SCHEMA, 'source': p['source'],
            'working_source': deepcopy(w['source']), 'operations': p['operations'],
            'profile': (profile_builder or matrix_column_profile)(deepcopy(w)), 'diagnostics': p['diagnostics'],
            'page': page, 'page_size': size, 'page_count': pages,
            'columns': deepcopy(w['columns']),
            'rows': deepcopy(w['rows'][page * size:(page + 1) * size])}


def matrix_workbench_export(snapshot: dict, request: dict, *, value_encoding: str | None = None) -> dict:
    """Finalize the exact previewed recipe/layout into raw CSV/TSV + a sidecar.

    CSV cannot distinguish absent, null and empty text; the manifest records
    the missing cell positions and stable identities, as well as the checksum.
    The default remains the legacy blank-cell + sidecar format. Owners can
    opt into MATRIX_NULL_ENCODING_SCHEMA for explicit null/empty tokens.
    Text is preserved (including spreadsheet formula-like strings).
    """
    _fields(request, ('source', 'working_source', 'operations', 'column_ids', 'row_ids', 'format'),
            'workbench export request')
    s = _source(snapshot, request['source'])
    if value_encoding not in (None, MATRIX_NULL_ENCODING_SCHEMA):
        raise TableContractError('Unsupported matrix value encoding')
    fmt = request['format']
    if fmt not in ('csv', 'tsv'):
        raise TableContractError('Matrix export format must be csv or tsv')
    p = preview_matrix_transformations(s, request['operations'])
    if p['snapshot']['source'] != request['working_source']:
        raise TableContractError('Working revision changed; preview the recipe before exporting')
    plan = matrix_transformation_plan(s, operations=request['operations'],
                                      column_ids=request['column_ids'], row_ids=request['row_ids'])
    final = extract_transformed_matrix(s, plan)
    columns, rows = final['columns'], final['rows']
    titles = [c['title'] for c in columns]
    if len(titles) != len(set(titles)):
        raise TableContractError('Duplicate export column titles; rename before extraction')
    buffer = StringIO(newline='')
    writer = csv.writer(buffer, delimiter=',' if fmt == 'csv' else '\t', lineterminator='\r\n')
    writer.writerow(titles)
    absent, null = [], []
    for i, row in enumerate(rows):
        values = row['values']
        line = []
        for j, col in enumerate(columns):
            cid = col['id']
            if cid not in values:
                absent.append([i, j])
            elif values[cid] is None:
                null.append([i, j])
            line.append(encode_matrix_value(values.get(cid)) if value_encoding else _text(values.get(cid)))
        writer.writerow(line)
    content = buffer.getvalue()
    manifest = {'schema': MATRIX_EXPORT_SCHEMA, 'format': fmt, 'encoding': 'utf-8',
                'sha256': sha256(content.encode('utf-8')).hexdigest(),
                'columns': columns, 'row_ids': [r['id'] for r in rows],
                'missing_cells': {'index_base': 0, 'absent': absent, 'null': null},
                'provenance': final['provenance']}
    if value_encoding:
        manifest['null_encoding'] = matrix_null_encoding()
    return {'schema': MATRIX_EXPORT_SCHEMA, 'text': content, 'manifest': manifest}
