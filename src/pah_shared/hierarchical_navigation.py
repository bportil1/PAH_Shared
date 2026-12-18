"""HDM-03: lazy, read-only navigation of owner-resolved structured cells.

The trusted owning module supplies a *callable* for child-page resolution. No
filesystem, network, source parsing, or cross-matrix dereferencing occurs here.
Pages are revision-bound, position-checked, merged atomically, and keep the
HDM-01 node identities and source-cell anchor unchanged.
"""
from __future__ import annotations

from copy import deepcopy
from typing import Any, Callable, Mapping

from .hierarchical_matrix import (
    HIERARCHICAL_DATAMATRIX_SCHEMA,
    HierarchicalMatrixContractError,
    validate_hierarchical_matrix,
)

HIERARCHICAL_CHILDREN_REQUEST_SCHEMA = 'pah-shared.hierarchical-children-request@1'
HIERARCHICAL_CHILDREN_PAGE_SCHEMA = 'pah-shared.hierarchical-children-page@1'
_CONTAINER = frozenset({'array', 'object'})


class HierarchicalNavigationError(HierarchicalMatrixContractError):
    """Navigation is unavailable or a returned owner page failed validation."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        super().__init__(f'{code}: {message}')


def _raise(code: str, message: str) -> None:
    raise HierarchicalNavigationError(code, message)


def _nonnegative(value: Any, field: str) -> int:
    if type(value) is not int or value < 0:
        _raise('invalid_request', f'{field} must be a nonnegative integer')
    return value


def _positive(value: Any, field: str) -> int:
    result = _nonnegative(value, field)
    if result == 0:
        _raise('invalid_request', f'{field} must be positive')
    return result


def _string(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value or '\x00' in value:
        _raise('invalid_request', f'{field} must be nonempty text without NUL')
    return value


def _pointer(segments: list[dict]) -> str:
    return ''.join('/' + (str(s['index']) if 'index' in s else
                          s['key'].replace('~', '~0').replace('/', '~1'))
                   for s in segments)


class HierarchicalMatrixNavigator:
    """An offline index for a single pinned HDM-01 reference.

    ``resolve_children(request)`` is injected by an *authorized owner*, not
    taken from untrusted document fields. Owner access checks and source
    reopening belong to the caller. A resolver receives only the immutable
    source identity, owner token, parent identity/path, and requested page.

    Neither this class nor its paging API impose a dataset-wide node limit.
    ``limit`` is only the caller's requested per-page size, not a ceiling.
    """

    def __init__(
        self, document: Mapping[str, Any], *,
        expected_source: Mapping[str, Any] | None = None,
        resolve_children: Callable[[dict], Mapping[str, Any]] | None = None,
    ) -> None:
        if resolve_children is not None and not callable(resolve_children):
            _raise('invalid_request', 'resolve_children must be an owner-provided callable')
        self._document = validate_hierarchical_matrix(document, expected_source=expected_source)
        self._nodes = {node['id']: node for node in self._document['nodes']}
        self._roots = {
            cell['root_id']: {'row_id': cell['row_id'], 'column_id': cell['column_id']}
            for cell in self._document['cells'] if cell['state'] == 'present'
        }
        self._cells = {(c['row_id'], c['column_id']): c for c in self._document['cells']}
        self._positions: dict[str, dict[int, str]] = {}
        self._known_children: dict[str, set[str]] = {}
        self._resolve_children = resolve_children

        # An HDM-01 snapshot can include immediate children. Fully loaded
        # containers have deterministic positions: array indexes or original
        # object insertion order. Partial object children have *unknown*
        # positions until the owner supplies an ordered page.
        grouped: dict[str, list[dict]] = {}
        for node in self._document['nodes']:
            if node['parent_id'] is not None:
                grouped.setdefault(node['parent_id'], []).append(node)
        for parent_id, children in grouped.items():
            self._known_children[parent_id] = {child["id"] for child in children}
            parent = self._nodes[parent_id]
            if parent['kind'] == 'array':
                self._positions[parent_id] = {
                    node['segment']['index']: node['id'] for node in children
                }
            elif parent.get('child_count') == len(children):
                self._positions[parent_id] = {
                    position: node['id'] for position, node in enumerate(children)
                }

    @property
    def source(self) -> dict:
        return deepcopy(self._document['source'])

    def _node(self, node_id: str) -> dict:
        _string(node_id, 'node_id')
        try:
            return self._nodes[node_id]
        except KeyError:
            _raise('unloaded_node', f'Unknown or not-yet-loaded node {node_id!r}')

    def _path(self, node_id: str) -> dict:
        node = self._node(node_id)
        segments: list[dict] = []
        breadcrumb_nodes = [node]
        while node['parent_id'] is not None:
            segments.append(node['segment'])
            node = self._nodes[node['parent_id']]
            breadcrumb_nodes.append(node)
        segments.reverse()
        if node['id'] not in self._roots:
            _raise('invalid_index', 'Node has no authorized cell root')
        breadcrumbs = [
            {'id': item['id'], 'label': item['label'], 'kind': item['kind']}
            for item in reversed(breadcrumb_nodes)
        ]
        return {
            'source': self.source, 'matrix_id': self._document['matrix_id'],
            'cell': deepcopy(self._roots[node['id']]), 'node_id': node_id,
            'segments': deepcopy(segments), 'json_pointer': _pointer(segments),
            'breadcrumbs': breadcrumbs,
        }

    def node_path(self, node_id: str) -> dict:
        """Return typed path, escaped pointer, and local-label breadcrumbs."""
        return self._path(node_id)

    def cell_root(self, row_id: str, column_id: str) -> dict:
        """Resolve a bound matrix cell without treating unknown as absent."""
        _string(row_id, 'row_id')
        _string(column_id, 'column_id')
        cell = self._cells.get((row_id, column_id))
        if cell is None:
            _raise('unbound_cell', 'Cell was not included in the HDM binding')
        if cell['state'] == 'absent':
            return {'state': 'absent', 'source': self.source,
                    'matrix_id': self._document['matrix_id'],
                    'cell': {'row_id': row_id, 'column_id': column_id}, 'node': None}
        return {'state': 'present', 'source': self.source,
                'matrix_id': self._document['matrix_id'],
                'cell': {'row_id': row_id, 'column_id': column_id},
                'node': self.resolve_node(cell['root_id'])}

    def node_summary(self, node_id: str) -> dict:
        """Small structural summary; no source or children are fetched."""
        node = self._node(node_id)
        positions = self._positions.get(node_id, {})
        known = self._known_children.get(node_id, set())
        count = node.get('child_count')
        if node['kind'] not in _CONTAINER:
            state = 'not_applicable'
        elif count is not None and len(positions) == count:
            state = 'complete'
        elif known:
            state = 'partial'
        else:
            state = 'unresolved'
        return {
            'id': node_id, 'parent_id': node['parent_id'],
            'label': node['label'], 'kind': node['kind'],
            'child_count': count, 'loaded_child_count': len(known),
            'children_status': state, 'has_children_ref': 'children_ref' in node,
            'child_matrix_ref': deepcopy(node.get('child_matrix_ref')),
        }

    def resolve_node(self, node_id: str) -> dict:
        """Resolve a currently indexed node and its source-bound location."""
        return {'node': deepcopy(self._node(node_id)),
                'summary': self.node_summary(node_id),
                'path': self.node_path(node_id)}

    def _cached(self, parent_id: str, offset: int, limit: int) -> dict | None:
        parent = self._nodes[parent_id]
        count = parent.get('child_count')
        if count is None:
            return None
        end = min(count, offset + limit)
        positions = self._positions.get(parent_id, {})
        if any(i not in positions for i in range(offset, end)):
            return None
        return self._result(parent_id, offset, end)

    def _result(self, parent_id: str, offset: int, end: int) -> dict:
        parent = self._nodes[parent_id]
        positions = self._positions.get(parent_id, {})
        total = parent.get('child_count')
        return {
            'schema': HIERARCHICAL_CHILDREN_PAGE_SCHEMA,
            'source': self.source, 'matrix_id': self._document['matrix_id'],
            'parent_id': parent_id, 'offset': offset,
            'total': total,
            'items': [{'position': i, 'node': deepcopy(self._nodes[positions[i]])}
                      for i in range(offset, end)],
            'next_offset': end if total is None or end < total else None,
        }

    def _check_page(self, page: Any, parent: dict, offset: int, limit: int) -> tuple[list[dict], int | None]:
        if not isinstance(page, Mapping):
            _raise('invalid_page', 'Owner must return a page mapping')
        required = {'schema', 'source', 'matrix_id', 'parent_id', 'children_ref',
                    'offset', 'items', 'next_offset'}
        extras = set(page) - required - {'total'}
        missing = required - set(page)
        if extras or missing:
            _raise('invalid_page', f'Unknown {sorted(extras)} or missing {sorted(missing)} fields')
        if page['schema'] != HIERARCHICAL_CHILDREN_PAGE_SCHEMA:
            _raise('invalid_page', 'Unsupported owner child-page schema')
        if (page['source'] != self._document['source'] or
            page['matrix_id'] != self._document['matrix_id'] or
            page['parent_id'] != parent['id'] or
            page['children_ref'] != parent.get('children_ref') or
            page['offset'] != offset):
            _raise('stale_page', 'Page does not match the authorized source, revision, or parent')
        items = page['items']
        if not isinstance(items, list) or len(items) > limit:
            _raise('invalid_page', 'Owner must return at most the requested page size')
        declared_total = parent.get('child_count')
        if 'total' in page and page['total'] is not None:
            total = _nonnegative(page['total'], 'total')
            if declared_total is not None and total != declared_total:
                _raise('stale_page', 'Owner child count changed since source binding')
        else:
            total = declared_total
        if total is not None and offset + len(items) > total:
            _raise('invalid_page', 'Page exceeds the parent child count')
        next_offset = page['next_offset']
        if next_offset is not None:
            if _nonnegative(next_offset, 'next_offset') != offset + len(items) or not items:
                _raise('invalid_page', 'Nonterminal pages must advance without gaps')
            if total is not None and next_offset >= total:
                _raise('invalid_page', 'Terminal page must not report a continuation')
        elif total is not None and offset + len(items) != total:
            _raise('invalid_page', 'Owner ended a page before all children were reported')
        if total is not None and offset > total:
            _raise('invalid_page', 'Page offset exceeds child count')
        seen_ids: set[str] = set()
        seen_segments: set[tuple[str, Any]] = set()
        verified: list[dict] = []
        for i, item in enumerate(items):
            if not isinstance(item, dict) or set(item) != {'position', 'node'}:
                _raise('invalid_page', f'items[{i}] must contain position and node')
            position = _nonnegative(item['position'], 'position')
            if position != offset + i:
                _raise('invalid_page', 'Owner page positions must be contiguous and ordered')
            node = item['node']
            if not isinstance(node, dict) or node.get('parent_id') != parent['id']:
                _raise('invalid_page', 'Returned node must be an immediate child of the parent')
            if type(node.get('id')) is not str or not node['id']:
                _raise('invalid_page', 'Returned node ID must be nonempty text')
            if node['id'] in seen_ids:
                _raise('invalid_page', 'Duplicate child node ID')
            seen_ids.add(node['id'])
            segment = node.get('segment')
            if not isinstance(segment, dict) or len(segment) != 1:
                _raise('invalid_page', 'Child must provide a typed path segment')
            segtype = 'index' if parent['kind'] == 'array' else 'key'
            if set(segment) != {segtype}:
                _raise('invalid_page', 'Child path segment does not match parent kind')
            segvalue = segment[segtype]
            if segtype == 'index' and (type(segvalue) is not int or segvalue != position):
                _raise('invalid_page', 'Array child index must match its absolute position')
            if segtype == 'key' and (not isinstance(segvalue, str) or '\x00' in segvalue):
                _raise('invalid_page', 'Object key must be text without NUL')
            key = (segtype, segvalue)
            if key in seen_segments:
                _raise('invalid_page', 'Duplicate child path segment')
            seen_segments.add(key)
            verified.append(node)
        # An unknown child count becomes known when the owner reaches EOF.
        if total is None and next_offset is None:
            total = offset + len(items)
        return verified, total

    def list_children(self, parent_id: str, *, offset: int = 0, limit: int = 100) -> dict:
        """Page direct children only; additional descendants stay owner-held.

        The owner callback is only invoked for a missing page, with no hidden
        I/O or untrusted locator dereferencing. A returned page is validated
        and merged *atomically*. Errors are explicit, never an empty fallback.
        """
        _nonnegative(offset, 'offset')
        _positive(limit, 'limit')
        parent = self._node(parent_id)
        if parent['kind'] not in _CONTAINER:
            _raise('not_container', 'Scalar nodes cannot list children')
        cached = self._cached(parent_id, offset, limit)
        if cached is not None:
            return cached
        if self._resolve_children is None or 'children_ref' not in parent:
            _raise('unresolved_children', 'This node requires an authorized owner child resolver')
        request = {
            'schema': HIERARCHICAL_CHILDREN_REQUEST_SCHEMA,
            'source': self.source, 'matrix_id': self._document['matrix_id'],
            'cell': self._path(parent_id)['cell'],
            'parent_id': parent_id, 'parent_path': self._path(parent_id)['segments'],
            'children_ref': parent['children_ref'], 'offset': offset, 'limit': limit,
        }
        try:
            page = self._resolve_children(deepcopy(request))
        except Exception as exc:
            _raise('owner_error', f'Owner could not resolve the requested page: {exc}')
        verified, total = self._check_page(page, parent, offset, limit)
        before_positions = self._positions.get(parent_id, {})
        added_nodes = []
        proposed_positions = before_positions.copy()
        proposed_known = self._known_children.get(parent_id, set()).copy()
        for i, node in enumerate(verified):
            position = offset + i
            old_id = proposed_positions.get(position)
            if old_id is not None and old_id != node['id']:
                _raise('conflicting_page', f'Position {position} changed identity')
            if any(existing_position != position and existing_id == node['id']
                   for existing_position, existing_id in proposed_positions.items()):
                _raise('conflicting_page', 'One node ID cannot occupy multiple child positions')
            prior = self._nodes.get(node['id'])
            if prior is not None and prior != node:
                _raise('conflicting_page', f'Node {node["id"]!r} changed contents')
            if prior is None:
                added_nodes.append(deepcopy(node))
            proposed_positions[position] = node['id']
            proposed_known.add(node['id'])
        # The full HDM-01 validator enforces duplicate path segments,
        # parent cycles, scalar types, owner references and count invariants.
        candidate = deepcopy(self._document)
        if total is not None and 'child_count' not in parent:
            next(p for p in candidate['nodes'] if p['id'] == parent_id)['child_count'] = total
        candidate['nodes'].extend(added_nodes)
        try:
            candidate = validate_hierarchical_matrix(candidate, expected_source=self._document['source'])
        except HierarchicalMatrixContractError as exc:
            _raise('invalid_page', str(exc))
        self._document = candidate
        self._nodes = {node['id']: node for node in candidate['nodes']}
        self._positions[parent_id] = proposed_positions
        self._known_children[parent_id] = proposed_known
        return self._result(parent_id, offset, offset + len(verified))

    def resolve_path(
        self, row_id: str, column_id: str, segments: list[dict], *, page_size: int = 100,
    ) -> dict:
        """Lazily follow typed segments from a bound cell, including unloaded nodes.

        Array positions are directly addressable; object keys are found through
        owner paging in source order. This operation has no fixed depth limit.
        """
        _positive(page_size, 'page_size')
        if not isinstance(segments, list):
            _raise('invalid_request', 'segments must be a list of typed path segments')
        root = self.cell_root(row_id, column_id)
        if root['state'] == 'absent':
            _raise('absent_cell', 'Cannot navigate into an absent cell')
        node_id = root['node']['node']['id']
        for segment in segments:
            node = self._node(node_id)
            if node['kind'] not in _CONTAINER:
                _raise('not_container', 'Cannot navigate through a scalar node')
            segtype = 'index' if node['kind'] == 'array' else 'key'
            if not isinstance(segment, dict) or set(segment) != {segtype}:
                _raise('invalid_request', 'Path segment does not match parent kind')
            wanted = segment[segtype]
            if segtype == 'index':
                _nonnegative(wanted, 'index')
                page = self.list_children(node_id, offset=wanted, limit=1)
                if not page['items']:
                    _raise('missing_child', 'Array index does not exist')
                node_id = page['items'][0]['node']['id']
            else:
                if type(wanted) is not str or '\x00' in wanted:
                    _raise('invalid_request', 'Object key must be text without NUL')
                already_loaded = next((child_id for child_id in
                                       self._known_children.get(node_id, set())
                                       if self._nodes[child_id]['segment'] == {'key': wanted}), None)
                if already_loaded is not None:
                    node_id = already_loaded
                    continue
                offset = 0
                while True:
                    page = self.list_children(node_id, offset=offset, limit=page_size)
                    found = next((entry['node']['id'] for entry in page['items']
                                  if entry['node']['segment']['key'] == wanted), None)
                    if found is not None:
                        node_id = found
                        break
                    if page['next_offset'] is None:
                        _raise('missing_child', f'Object property {wanted!r} does not exist')
                    offset = page['next_offset']
        return self.resolve_node(node_id)

    def child_matrix_reference(self, node_id: str) -> dict:
        """Return an opaque child-matrix handle, never fetch/rebind another source."""
        node = self._node(node_id)
        if 'child_matrix_ref' not in node:
            _raise('no_child_matrix', 'This node has no linked child DataMatrix')
        return {'parent': self.node_path(node_id),
                'child_matrix_ref': deepcopy(node['child_matrix_ref'])}

    def list_child_row_handles(self, array_node_id: str, *, offset: int = 0,
                               limit: int = 100) -> dict:
        """Paging-only child-row projection; row values come in HDM-07.

        Row identity is the structural child-node ID, NOT a generated row
        ordinal. This avoids flattening, lossy coercion, or duplicate rows.
        """
        if self._node(array_node_id)['kind'] != 'array':
            _raise('not_array', 'Child-matrix row handles require an array node')
        page = self.list_children(array_node_id, offset=offset, limit=limit)
        return {'source': page['source'], 'matrix_id': page['matrix_id'],
                'parent_id': array_node_id, 'offset': page['offset'],
                'total': page['total'], 'next_offset': page['next_offset'],
                'rows': [{'row_id': item['node']['id'],
                          'node_id': item['node']['id'],
                          'position': item['position'], 'kind': item['node']['kind']}
                         for item in page['items']]}
