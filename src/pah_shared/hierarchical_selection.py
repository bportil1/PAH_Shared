"""HDM-05: portable, source-pinned selection recipes for hierarchical cells.

This module never resolves a source, traverses user files or performs extraction.
The owning application reauthorizes each recipe and computes preview coverage.
Selections are ordered, disjoint, complete subtrees of ONE source cell. A later
projection sprint can generalize to multiple cells or partial field branches.
"""
from __future__ import annotations

from copy import deepcopy
from typing import Any, Mapping

from .hierarchical_matrix import HierarchicalMatrixContractError

HIERARCHICAL_SELECTION_SCHEMA = 'pah-shared.hierarchical-selection@1'
HIERARCHICAL_SELECTION_PREVIEW_SCHEMA = 'pah-shared.hierarchical-selection-preview@1'
_SELECTION_MODE = 'complete_subtree'


def _fail(message: str) -> None:
    raise HierarchicalMatrixContractError(message)


def _object(value: Any, label: str, required: set[str]):
    if not isinstance(value, dict) or set(value) != required:
        _fail(f'{label} must have exactly {sorted(required)}')
    return value


def _name(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip() or '\x00' in value:
        _fail(f'{label} must be nonempty text without NUL')
    return value


def _source(value: Any, label: str) -> dict:
    result = _object(value, label, {'owner', 'artifact_id', 'revision'})
    for field in ('owner', 'artifact_id', 'revision'):
        _name(result[field], f'{label}.{field}')
    return result


def _typed_path(segments: Any, label: str) -> tuple[tuple[str, str | int], ...]:
    if not isinstance(segments, list):
        _fail(f'{label} must be a typed path array')
    path = []
    for index, seg in enumerate(segments):
        if not isinstance(seg, dict) or len(seg) != 1:
            _fail(f'{label}[{index}] must have exactly one typed segment')
        if set(seg) == {'key'} and isinstance(seg['key'], str) and '\x00' not in seg['key']:
            path.append(('key', seg['key']))  # an empty JSON property key is valid
        elif set(seg) == {'index'} and type(seg['index']) is int and 0 <= seg['index'] <= 2**53 - 1:
            path.append(('index', seg['index']))
        else:
            _fail(f'{label}[{index}] must contain key:text or index:nonnegative safe integer')
    return tuple(path)


def canonical_selection_paths(selection: Mapping[str, Any]) -> tuple[tuple[tuple[str, str | int], ...], ...]:
    """Validate a complete recipe and return typed path tuples for owner use."""
    result = validate_hierarchical_selection(selection)
    return tuple(_typed_path(root['segments'], 'root.segments') for root in result['roots'])


def validate_hierarchical_selection(
    recipe: Mapping[str, Any], *, expected_source: Mapping[str, Any] | None = None,
    expected_matrix_id: str | None = None, expected_cell: Mapping[str, str] | None = None,
) -> dict:
    """Return a canonical detached recipe; reject duplicate or overlapping roots.

    A syntactically valid recipe does NOT authorize its source or prove a node
    exists. Owners must confirm source/cell and recompute each node ID from the
    original structured value. The optional expected arguments prevent accidental
    cross-source reuse by a caller that already holds an authoritative binding.
    """
    if not isinstance(recipe, Mapping):
        _fail('selection recipe must be a mapping')
    result = deepcopy(dict(recipe))
    _object(result, 'selection', {'schema','source','matrix_id','cell','mode','roots'})
    if result['schema'] != HIERARCHICAL_SELECTION_SCHEMA:
        _fail('Unsupported hierarchical selection schema')
    source = _source(result['source'], 'source')
    if expected_source is not None and source != _source(dict(expected_source), 'expected_source'):
        _fail('Selection source identity/revision is stale or foreign')
    _name(result['matrix_id'], 'matrix_id')
    if expected_matrix_id is not None and result['matrix_id'] != expected_matrix_id:
        _fail('Selection does not belong to this matrix')
    cell = _object(result['cell'], 'cell', {'row_id','column_id'})
    for field in ('row_id','column_id'):
        _name(cell[field], f'cell.{field}')
    if expected_cell is not None and cell != _object(dict(expected_cell), 'expected_cell', {'row_id','column_id'}):
        _fail('Selection belongs to another cell')
    if result['mode'] != _SELECTION_MODE:
        _fail('Only complete_subtree selection is supported in HDM-05')
    roots = result['roots']
    if not isinstance(roots, list) or not roots:
        _fail('Selection requires at least one root')
    paths: list[tuple[tuple[str, str | int], ...]] = []
    ids: set[str] = set()
    for i, root in enumerate(roots):
        _object(root, f'roots[{i}]', {'node_id','segments'})
        ident = _name(root['node_id'], f'roots[{i}].node_id')
        if ident in ids:
            _fail('Duplicate selected node identity')
        ids.add(ident)
        path = _typed_path(root['segments'], f'roots[{i}].segments')
        for existing in paths:
            prefix = min(len(existing), len(path))
            if existing[:prefix] == path[:prefix]:
                _fail('Selection roots overlap (duplicate or ancestor/descendant); choose disjoint roots')
        paths.append(path)
    return result
