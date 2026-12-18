"""HDM-03: owner-paged hierarchical DataMatrix navigation, offline only."""
from __future__ import annotations

from copy import deepcopy

import pytest

from pah_shared import (
    HIERARCHICAL_DATAMATRIX_SCHEMA, HIERARCHICAL_CHILDREN_PAGE_SCHEMA,
    HIERARCHICAL_CHILDREN_REQUEST_SCHEMA, HierarchicalMatrixNavigator,
    HierarchicalNavigationError, validate_hierarchical_matrix,
)

SOURCE = {'owner': 'ML_Lab', 'artifact_id': 'fixture', 'revision': 'sha256:static-r1'}


def node(node_id, parent, kind, *, key=None, index=None, count=None, children=False, value=None):
    data = {'id': node_id, 'parent_id': parent, 'kind': kind}
    if key is not None:
        data['segment'] = {'key': key}
    if index is not None:
        data['segment'] = {'index': index}
    if kind in ('array', 'object'):
        if count is not None:
            data['child_count'] = count
        if children:
            data['children_ref'] = f'opaque:{node_id}:children'
    else:
        data['inline_value'] = value
    return data


def fixture():
    return {
        'schema': HIERARCHICAL_DATAMATRIX_SCHEMA,
        'source': deepcopy(SOURCE), 'matrix_id': 'matrix-one',
        'cells': [
            {'row_id': 'row-1', 'column_id': 'Events', 'state': 'present',
             'root_id': 'events', 'source_ref': 'owner:cell-one'},
            {'row_id': 'row-2', 'column_id': 'Events', 'state': 'absent'},
            {'row_id': 'row-3', 'column_id': 'Events', 'state': 'present',
             'root_id': 'null-root', 'source_ref': 'owner:null-cell'},
        ],
        'nodes': [node('events', None, 'array', count=4, children=True),
                  node('null-root', None, 'null')],
    }


def owner_tree():
    tree = {'events': [
        node(f'eop{i}', 'events', 'object', index=i, count=6, children=True)
        for i in range(4)
    ]}
    for i in range(4):
        tree[f'eop{i}'] = [
            node(f'eop{i}:{name}', f'eop{i}', kind, key=name,
                 count=count, children=(kind in ('array', 'object') and count != 0), value=value)
            for name, kind, count, value in [
                ('attribute1', 'string', None, ''),
                ('attribute2', 'string', None, 'Unknown'),
                ('attribute3', 'string', None, f'eop{i}'),
                ('attribute4', 'string', None, 'End Of Program'),
                ('attribute5', 'string', None, 'test station'),
                ('attribute6', 'array', 1, None),
            ]
        ]
        tree[f'eop{i}:attribute6'] = [
            node(f'eop{i}:attribute6:0', f'eop{i}:attribute6', 'string', index=0,
                 value='TEST passed.' if i == 3 else 'TEST Failed.')
        ]
    return tree


def make_resolver(tree, recorded=None):
    def resolve(request):
        if recorded is not None:
            recorded.append(deepcopy(request))
        assert request['schema'] == HIERARCHICAL_CHILDREN_REQUEST_SCHEMA
        assert request['source'] == SOURCE
        values = tree[request['parent_id']]
        start, end = request['offset'], request['offset'] + request['limit']
        subset = values[start:end]
        total = len(values)
        return {
            'schema': HIERARCHICAL_CHILDREN_PAGE_SCHEMA, 'source': request['source'],
            'matrix_id': request['matrix_id'], 'parent_id': request['parent_id'],
            'children_ref': request['children_ref'], 'offset': start,
            'items': [{'position': start + i, 'node': deepcopy(value)}
                      for i, value in enumerate(subset)],
            'total': total, 'next_offset': start + len(subset)
            if start + len(subset) < total else None,
        }
    return resolve


def fails(code, action):
    with pytest.raises(HierarchicalNavigationError) as info:
        action()
    assert info.value.code == code


def test_lazy_array_path_and_roundtrip_breadcrumbs():
    original = fixture()
    calls = []
    nav = HierarchicalMatrixNavigator(original, expected_source=SOURCE,
                                      resolve_children=make_resolver(owner_tree(), calls))
    assert nav.node_summary('events')['children_status'] == 'unresolved'
    resolved = nav.resolve_path('row-1', 'Events', [
        {'index': 2}, {'key': 'attribute6'}, {'index': 0}], page_size=2)
    assert resolved['node']['inline_value'] == 'TEST Failed.'
    path = resolved['path']
    assert path['json_pointer'] == '/2/attribute6/0'
    assert path['segments'] == [{'index': 2}, {'key': 'attribute6'}, {'index': 0}]
    assert [b['label'] for b in path['breadcrumbs']] == [
        'Events', '[2]', 'attribute6', '[0]']
    assert [call['parent_id'] for call in calls] == [
        'events', 'eop2', 'eop2', 'eop2', 'eop2:attribute6']
    assert calls[0]['offset'] == 2 and calls[0]['limit'] == 1
    assert nav.node_path('events')['json_pointer'] == ''
    assert nav.resolve_node('eop2:attribute6')['node']['child_count'] == 1
    assert original == fixture()  # no original snapshot mutation


def test_page_order_cache_and_row_handles():
    calls = []
    nav = HierarchicalMatrixNavigator(fixture(), resolve_children=make_resolver(owner_tree(), calls))
    one = nav.list_children('events', limit=2)
    two = nav.list_children('events', offset=2, limit=2)
    assert [x['node']['id'] for x in one['items']] == ['eop0', 'eop1']
    assert [x['node']['id'] for x in two['items']] == ['eop2', 'eop3']
    assert one['next_offset'] == 2 and two['next_offset'] is None
    assert nav.node_summary('events')['children_status'] == 'complete'
    assert nav.list_children('events', limit=4)['items'][3]['node']['id'] == 'eop3'
    assert len(calls) == 2
    rows = nav.list_child_row_handles('events', offset=1, limit=2)
    assert [r['row_id'] for r in rows['rows']] == ['eop1', 'eop2']
    assert all('values' not in r for r in rows['rows'])
    assert len(calls) == 2


def test_absent_null_unknown_and_non_container_are_distinct():
    nav = HierarchicalMatrixNavigator(fixture())
    assert nav.cell_root('row-2', 'Events')['state'] == 'absent'
    assert nav.cell_root('row-3', 'Events')['node']['node']['inline_value'] is None
    fails('unbound_cell', lambda: nav.cell_root('row-99', 'Events'))
    fails('absent_cell', lambda: nav.resolve_path('row-2', 'Events', []))
    fails('not_container', lambda: nav.list_children('null-root'))
    fails('unloaded_node', lambda: nav.resolve_node('eop1'))
    fails('unresolved_children', lambda: nav.list_children('events'))
    fails('missing_child', lambda: HierarchicalMatrixNavigator(fixture(),
        resolve_children=make_resolver(owner_tree())).resolve_path('row-1', 'Events',
            [{'index': 400}]))


def test_invalid_pages_are_atomic_and_do_not_drop_or_silently_skip_nodes():
    variants = [
        ('stale_page', lambda p: p['source'].update(revision='stale')),
        ('stale_page', lambda p: p.update(matrix_id='foreign')),
        ('stale_page', lambda p: p.update(children_ref='foreign')),
        ('stale_page', lambda p: p.update(total=999)),
        ('invalid_page', lambda p: p['items'][0].update(position=4)),
        ('invalid_page', lambda p: p.update(next_offset=None)),
        ('invalid_page', lambda p: p['items'][0]['node'].update(parent_id='other')),
        ('invalid_page', lambda p: p['items'][0]['node']['segment'].update(index=3)),
        ('invalid_page', lambda p: p['items'][0]['node'].update(kind='not-kind')),
        ('invalid_page', lambda p: p['items'][0]['node'].update(child_count=-1)),
    ]
    owner = make_resolver(owner_tree())
    for code, mutation in variants:
        nav = HierarchicalMatrixNavigator(fixture())
        def corrupt(request):
            page = owner(request)
            mutation(page)
            return page
        nav._resolve_children = corrupt
        fails(code, lambda: nav.list_children('events', limit=2))
        assert nav.node_summary('events')['loaded_child_count'] == 0
        assert nav.node_summary('events')['children_status'] == 'unresolved'
        fails('unloaded_node', lambda: nav.resolve_node('eop0'))


def test_invalid_requests_conflicts_and_owner_failure():
    nav = HierarchicalMatrixNavigator(fixture(), resolve_children=make_resolver(owner_tree()))
    fails('invalid_request', lambda: nav.list_children('events', offset=-1))
    fails('invalid_request', lambda: nav.list_children('events', limit=0))
    fails('invalid_request', lambda: nav.list_children('events', offset=True))
    fails('invalid_request', lambda: nav.resolve_path('row-1', 'Events', ['0']))
    fails('invalid_request', lambda: nav.resolve_path('row-1', 'Events', [{'key': '0'}]))
    fails('not_array', lambda: nav.list_child_row_handles('null-root'))
    fails('no_child_matrix', lambda: nav.child_matrix_reference('events'))
    nav.list_children('events', limit=2)
    def mismatch(request):
        p = make_resolver(owner_tree())(request)
        p['items'][0]['node']['id'] = 'changed-id'
        return p
    nav._resolve_children = mismatch
    fails('conflicting_page', lambda: nav.list_children('events', offset=1, limit=3))
    assert nav.resolve_node('eop1')['node']['id'] == 'eop1'
    def error(_request):
        raise PermissionError('not authorized')
    nav._resolve_children = error
    fails('owner_error', lambda: nav.list_children('events', offset=2, limit=2))


def test_partial_object_order_and_escaped_typed_segments():
    doc = fixture()
    doc['nodes'].append(node('eop0', 'events', 'object', index=0, count=2, children=True))
    owner_tree_map = {
        'eop0': [node('n1', 'eop0', 'string', key='0/a~b', value='found'),
                 node('n2', 'eop0', 'array', key='', count=0)],
    }
    nav = HierarchicalMatrixNavigator(doc, resolve_children=make_resolver(owner_tree_map))
    result = nav.resolve_path('row-1', 'Events', [{'index': 0}, {'key': '0/a~b'}])
    assert result['path']['json_pointer'] == '/0/0~1a~0b'
    assert result['path']['breadcrumbs'][-1]['label'] == '0/a~b'
    blank = nav.resolve_path('row-1', 'Events', [{'index': 0}, {'key': ''}])
    assert blank['node']['kind'] == 'array'
    assert nav.list_children('n2')['items'] == []


def test_unknown_count_becomes_known_only_at_owner_terminal_page():
    doc = fixture()
    del doc['nodes'][0]['child_count']
    tree = owner_tree()
    nav = HierarchicalMatrixNavigator(doc, resolve_children=make_resolver(tree))
    assert nav.list_children('events', limit=2)['total'] is not None  # owner supplied count
    assert nav.node_summary('events')['child_count'] == 4
    # Owner may omit counts for open-ended streams but must signal every page.
    def unknown(request):
        p = make_resolver(tree)(request)
        del p['total']
        return p
    stream = HierarchicalMatrixNavigator(doc, resolve_children=unknown)
    assert stream.list_children('events', limit=2)['total'] is None
    assert stream.node_summary('events')['children_status'] == 'partial'
    assert stream.list_children('events', offset=2, limit=2)['total'] == 4
    assert stream.node_summary('events')['children_status'] == 'complete'


def test_deep_navigation_is_iterative_and_has_no_fixed_depth_limit():
    chain_length = 1250
    doc = fixture()
    doc['nodes'][0]['child_count'] = 1
    def resolver(request):
        assert request['offset'] == 0
        n = int(request['parent_id'][1:]) if request['parent_id'].startswith('d') else -1
        next_id = f'd{n + 1}'
        descriptor = (node(next_id, request['parent_id'], 'object', index=0, count=1, children=True)
                      if n < chain_length - 2 else
                      node(next_id, request['parent_id'], 'string', index=0, value='end'))
        return {'schema': HIERARCHICAL_CHILDREN_PAGE_SCHEMA, 'source': request['source'],
                'matrix_id': request['matrix_id'], 'parent_id': request['parent_id'],
                'children_ref': request['children_ref'], 'offset': 0,
                'items': [{'position': 0, 'node': descriptor}], 'total': 1,
                'next_offset': None}
    # All descendants are object keys from d0 onward, not array indexes.
    def resolver2(request):
        p = resolver(request)
        if request['parent_id'] != 'events':
            p['items'][0]['node']['segment'] = {'key': 'child'}
        return p
    nav = HierarchicalMatrixNavigator(doc, resolve_children=resolver2)
    first = nav.list_children('events', limit=1)['items'][0]['node']['id']
    current = first
    for i in range(chain_length - 1):
        if nav.node_summary(current)['kind'] == 'string':
            break
        current = nav.list_children(current, limit=1)['items'][0]['node']['id']
    assert nav.node_path(current)['segments'][-1] == {'key': 'child'}
    assert nav.resolve_node(current)['node']['kind'] == 'string'


def test_preloaded_partial_object_node_can_be_navigated_by_key_without_owner():
    doc = fixture()
    doc['nodes'].append(node('eop0', 'events', 'object', index=0, count=2, children=True))
    doc['nodes'].append(node('existing', 'eop0', 'string', key='present', value='value'))
    nav = HierarchicalMatrixNavigator(doc)
    assert nav.node_summary('eop0')['loaded_child_count'] == 1
    assert nav.node_summary('eop0')['children_status'] == 'partial'
    assert nav.resolve_path('row-1', 'Events', [
        {'index': 0}, {'key': 'present'}])['node']['inline_value'] == 'value'
    fails('unresolved_children', lambda: nav.list_children('eop0'))


def test_page_cannot_reassign_an_existing_node_id_to_a_second_position():
    doc = fixture()
    nav = HierarchicalMatrixNavigator(doc)
    first = make_resolver(owner_tree())
    nav._resolve_children = first
    nav.list_children('events', offset=0, limit=1)
    def reused_id(request):
        p = first(request)
        p['items'][0]['node']['id'] = 'eop0'
        return p
    nav._resolve_children = reused_id
    fails('conflicting_page', lambda: nav.list_children('events', offset=1, limit=1))
    assert nav.node_summary('events')['loaded_child_count'] == 1


def test_external_child_matrix_ref_is_inspectable_not_followed():
    doc = fixture()
    doc['nodes'][0]['child_matrix_ref'] = {
        'source': {'owner': 'ML_Lab', 'artifact_id': 'xml-child', 'revision': 'r5'},
        'matrix_id': 'xml-matrix', 'locator': 'verified-owner-link',
    }
    nav = HierarchicalMatrixNavigator(doc)
    handle = nav.child_matrix_reference('events')
    assert handle['child_matrix_ref']['locator'] == 'verified-owner-link'
    assert handle['parent']['cell'] == {'row_id': 'row-1', 'column_id': 'Events'}
    handle['child_matrix_ref']['locator'] = 'changed'
    assert nav.child_matrix_reference('events')['child_matrix_ref']['locator'] == 'verified-owner-link'
