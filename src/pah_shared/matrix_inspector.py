"""Owner-supplied column metadata for the shared browser inspector."""
from copy import deepcopy

from .matrix_working import _complete, profile_matrix_columns, _STATISTICAL_TYPES
from .table_view import TableContractError

MATRIX_COLUMN_PROFILE_SCHEMA = "pah-shared.matrix-column-profile@1"
_INFERRED_TYPES = frozenset().union(*_STATISTICAL_TYPES.values(), {'unspecified'})


def matrix_column_profile(snapshot: dict, *, inference: dict | None = None) -> dict:
    """Expose exact complete-snapshot diagnostics, without raw rows or hidden columns.

    Optional owner inference is a suggestion, independent of storage kind and
    declared statistical meaning. It must refer to visible stable column IDs.
    Shared neither infers scientific types nor converts any source values.
    The owner must regenerate this payload on a source or working revision change.
    Selection is a proposal, not permission to export or mutate the snapshot.
    A transformed preview may be inspected, but it remains non-exportable.
    """
    s = _complete(snapshot)
    columns = profile_matrix_columns(s)
    if inference is not None:
        if not isinstance(inference, dict) or not set(inference) <= {c['column_id'] for c in columns}:
            raise TableContractError('Inference requires known visible column IDs')
        for col in columns:
            cid = col['column_id']
            if cid not in inference:
                continue
            item = inference[cid]
            if (not isinstance(item, dict) or set(item) != {'statistical_type', 'reason'}
                    or not isinstance(item['statistical_type'], str)
                    or item['statistical_type'] not in _INFERRED_TYPES
                    or not isinstance(item['reason'], str) or not item['reason'].strip()
                    or '\x00' in item['reason']):
                raise TableContractError(f'Invalid owner inference for {cid}')
            col['inferred_statistical_type'] = item['statistical_type']
            col['inference_reason'] = item['reason']
    return {
        "schema": MATRIX_COLUMN_PROFILE_SCHEMA,
        "source": deepcopy(s["source"]),
        "coverage": {"scope": "complete", "row_count": len(s["rows"])},
        "capabilities": {k: s["capabilities"][k] for k in ("select", "export")},
        "columns": columns,
    }
