"""Owner-supplied column metadata for the shared browser inspector."""
from copy import deepcopy

from .matrix_working import _complete, profile_matrix_columns

MATRIX_COLUMN_PROFILE_SCHEMA = "pah-shared.matrix-column-profile@1"


def matrix_column_profile(snapshot: dict) -> dict:
    """Expose exact complete-snapshot diagnostics, without raw rows or hidden columns.

    The owner must regenerate this payload on a source or working revision change.
    Selection is a proposal, not permission to export or mutate the snapshot.
    A transformed preview may be inspected, but it remains non-exportable.
    """
    s = _complete(snapshot)
    return {
        "schema": MATRIX_COLUMN_PROFILE_SCHEMA,
        "source": deepcopy(s["source"]),
        "coverage": {"scope": "complete", "row_count": len(s["rows"])},
        "capabilities": {k: s["capabilities"][k] for k in ("select", "export")},
        "columns": profile_matrix_columns(s),
    }
