"""HDM-06: portable, detached, semantically lossless JSON subtree artifact.

No filesystem access, networking, or persistence. The original source is pinned
in provenance; extracted roots are independent, with no dangling parent IDs.
Text content preserves JSON scalar types (including arbitrary precision integers)
across JavaScript transport by carrying it as a string, not as JS numbers.
Hashes detect accidental changes; they are NOT authentication signatures.
"""
from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import json
import math
from typing import Any, Mapping

from .hierarchical_matrix import HierarchicalMatrixContractError
from .hierarchical_selection import validate_hierarchical_selection

HIERARCHICAL_EXTRACTION_SCHEMA = 'pah-shared.hierarchical-subtree-extract@1'


def _fail(message: str) -> None:
    raise HierarchicalMatrixContractError(message)


def _sha(value: str) -> str:
    return 'sha256:' + sha256(value.encode('utf-8')).hexdigest()


def _canonical(value: Any) -> str:
    return json.dumps(value, ensure_ascii=True, separators=(',', ':'), sort_keys=True, allow_nan=False)


def _no_duplicate_keys(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            _fail(f'Duplicate JSON key {key!r} in extracted content')
        obj[key] = value
    return obj


def _finite(value: str) -> float:
    number = float(value)
    if not math.isfinite(number):
        _fail('Non-finite extracted JSON number')
    return number


def _reject(value: str):
    _fail(f'Unsupported JSON constant {value}')


def _parse(text: str) -> Any:
    if not isinstance(text, str):
        _fail('Extracted json_text must be a string')
    try:
        return json.loads(text, object_pairs_hook=_no_duplicate_keys,
                          parse_constant=_reject, parse_float=_finite)
    except (ValueError, TypeError, RecursionError, OverflowError) as exc:
        _fail(f'Extracted JSON cannot be decoded: {exc}')


def _kind(value: Any) -> str:
    if type(value) is dict: return 'object'
    if type(value) is list: return 'array'
    if value is None: return 'null'
    if type(value) is bool: return 'boolean'
    if type(value) is int: return 'integer'
    if type(value) is float: return 'number'
    if type(value) is str: return 'string'
    _fail('Unsupported extracted JSON value type')


def _binding_digest(selection: dict, source_text_sha256: str, roots: list[dict]) -> str:
    return _sha(_canonical({'selection': selection, 'source_text_sha256': source_text_sha256,
                            'roots': roots}))


def make_hierarchical_extraction(
    selection: Mapping[str, Any], *, source_text_sha256: str, roots: list[Mapping[str, Any]],
) -> dict:
    """Build a detached artifact from owner-authorized, complete JSON subtrees.

    ``roots`` must be in selection order and carry ``json_text`` and ``kind``.
    This constructor does not authorize the source; the owner must do so first.
    """
    recipe = validate_hierarchical_selection(selection)
    if not isinstance(source_text_sha256, str) or not source_text_sha256.startswith('sha256:') or len(source_text_sha256) != 71:
        _fail('source_text_sha256 must be a SHA-256 fingerprint')
    if not isinstance(roots, list) or len(roots) != len(recipe['roots']):
        _fail('Every selected subtree must have exactly one extracted root')
    prepared = []
    for i, (entry, root) in enumerate(zip(roots, recipe['roots'])):
        if not isinstance(entry, Mapping) or set(entry) != {'json_text', 'kind', 'label'}:
            _fail('Root entries must have json_text, kind, and label')
        value = _parse(entry['json_text'])
        if _kind(value) != entry['kind'] or not isinstance(entry['label'], str):
            _fail('Extracted root kind or label is invalid')
        fingerprint = _sha(entry['json_text'])
        prepared.append({'source_node_id': root['node_id'], 'source_segments': deepcopy(root['segments']),
                         'label': entry['label'], 'kind': entry['kind'], 'json_text': entry['json_text'],
                         'content_sha256': fingerprint,
                         'extracted_root_id': 'hdm-extracted-root:' + _sha(_canonical([i, root, fingerprint]))[7:]})
    digest = _binding_digest(recipe, source_text_sha256, prepared)
    artifact = {'schema': HIERARCHICAL_EXTRACTION_SCHEMA, 'scope': 'detached_unpublished',
                'artifact_id': 'hdm-extract:' + digest[7:],
                'derived_source': {'owner': 'ml_lab.hdm_extract', 'artifact_id': 'hdm-extract:' + digest[7:],
                                   'revision': digest},
                'source': deepcopy(recipe['source']), 'matrix_id': recipe['matrix_id'],
                'cell': deepcopy(recipe['cell']), 'selection': recipe,
                'source_text_sha256': source_text_sha256, 'roots': prepared,
                'content_fingerprint': digest}
    return validate_hierarchical_extraction(artifact, expected_selection=recipe)


def validate_hierarchical_extraction(
    artifact: Mapping[str, Any], *, expected_selection: Mapping[str, Any] | None = None,
) -> dict:
    """Verify structure, typed JSON, per-root hashes and detached root identity.

    The fingerprint is an integrity checksum, not a proof of a trusted producer.
    Caller-supplied artifacts must never grant filesystem or source access.
    """
    if not isinstance(artifact, Mapping):
        _fail('Extraction artifact must be a mapping')
    doc = deepcopy(dict(artifact))
    fields = {'schema', 'scope', 'artifact_id', 'derived_source', 'source', 'matrix_id',
              'cell', 'selection', 'source_text_sha256', 'roots', 'content_fingerprint'}
    if set(doc) != fields or doc['schema'] != HIERARCHICAL_EXTRACTION_SCHEMA or doc['scope'] != 'detached_unpublished':
        _fail('Unsupported or malformed extraction artifact')
    recipe = validate_hierarchical_selection(doc['selection'])
    if expected_selection is not None and recipe != validate_hierarchical_selection(expected_selection):
        _fail('Extraction was created for a different selection')
    if (doc['source'] != recipe['source'] or doc['matrix_id'] != recipe['matrix_id']
            or doc['cell'] != recipe['cell']):
        _fail('Extraction source, matrix or cell does not match the selection')
    source_hash = doc['source_text_sha256']
    if not isinstance(source_hash, str) or len(source_hash) != 71 or not source_hash.startswith('sha256:') or any(c not in '0123456789abcdef' for c in source_hash[7:]):
        _fail('Invalid original source text fingerprint')
    roots = doc['roots']
    if not isinstance(roots, list) or len(roots) != len(recipe['roots']):
        _fail('Extraction root count does not match selection')
    for i, (root, selected) in enumerate(zip(roots, recipe['roots'])):
        required = {'source_node_id', 'source_segments', 'label', 'kind', 'json_text', 'content_sha256', 'extracted_root_id'}
        if not isinstance(root, dict) or set(root) != required:
            _fail('Malformed extracted root entry')
        if root['source_node_id'] != selected['node_id'] or root['source_segments'] != selected['segments']:
            _fail('Extracted root does not match selected structural identity')
        if not isinstance(root['label'], str):
            _fail('Invalid extracted root label')
        value = _parse(root['json_text'])
        if root['kind'] != _kind(value):
            _fail('Extracted root JSON kind does not match content')
        content_hash = _sha(root['json_text'])
        if content_hash != root['content_sha256']:
            _fail('Extracted root content hash mismatch')
        expected_id = 'hdm-extracted-root:' + _sha(_canonical([i, selected, content_hash]))[7:]
        if root['extracted_root_id'] != expected_id:
            _fail('Extracted root identity mismatch')
    fingerprint = _binding_digest(recipe, source_hash, roots)
    if fingerprint != doc['content_fingerprint'] or doc['artifact_id'] != 'hdm-extract:' + fingerprint[7:]:
        _fail('Extraction artifact fingerprint mismatch')
    if doc['derived_source'] != {'owner': 'ml_lab.hdm_extract', 'artifact_id': doc['artifact_id'], 'revision': fingerprint}:
        _fail('Detached source binding mismatch')
    return doc
