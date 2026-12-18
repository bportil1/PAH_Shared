"""PAH_Shared: a standalone, offline scientific presentation library.

No host, scientific-engine, network, or database dependencies are imported here.
"""
from importlib.resources import files

from .table_view import TableContractError, select_view, validate_snapshot
from .matrix_working import (
    MATRIX_PLAN_SCHEMA, MATRIX_EXTRACTION_SCHEMA, profile_matrix_columns,
    grouped_matrix_columns, matrix_extraction_plan, extract_matrix,
)

from .matrix_transform import (
    MATRIX_TRANSFORM_PLAN_SCHEMA, MATRIX_TRANSFORM_PREVIEW_SCHEMA,
    MATRIX_TRANSFORM_EXTRACTION_SCHEMA, preview_matrix_transformations,
    matrix_transformation_plan, extract_transformed_matrix,
)

from .matrix_inspector import MATRIX_COLUMN_PROFILE_SCHEMA, matrix_column_profile

from .matrix_delimited import (MATRIX_NULL_ENCODING_SCHEMA, matrix_null_encoding,
                               encode_matrix_value, decode_matrix_delimited_records)

from .matrix_workbench import (MATRIX_WORKBENCH_PREVIEW_SCHEMA, MATRIX_EXPORT_SCHEMA,
                               matrix_workbench_preview, matrix_workbench_export)

from .hierarchical_matrix import (
    HIERARCHICAL_DATAMATRIX_SCHEMA, HIERARCHICAL_NODE_KINDS,
    HierarchicalMatrixContractError, validate_hierarchical_matrix,
    hierarchical_node_path,
)

from .hierarchical_navigation import (
    HIERARCHICAL_CHILDREN_REQUEST_SCHEMA, HIERARCHICAL_CHILDREN_PAGE_SCHEMA,
    HierarchicalNavigationError, HierarchicalMatrixNavigator,
)

from .hierarchical_selection import (
    HIERARCHICAL_SELECTION_SCHEMA, HIERARCHICAL_SELECTION_PREVIEW_SCHEMA,
    validate_hierarchical_selection, canonical_selection_paths,
)

from .hierarchical_extraction import (
    HIERARCHICAL_EXTRACTION_SCHEMA, make_hierarchical_extraction,
    validate_hierarchical_extraction,
)

from .hierarchical_child_matrix import (
    HIERARCHICAL_CHILD_MATRIX_SCHEMA, make_hierarchical_child_matrix,
    locate_hierarchical_child_cell,
)

from .hierarchical_projection import (
    HIERARCHICAL_PROJECTION_PLAN_SCHEMA, validate_hierarchical_projection_plan,
    make_hierarchical_projected_child_matrix, locate_hierarchical_projected_cell,
)

from .runtime_policy import (
    RUNTIME_POLICY_CONTRACT_VERSION, ExternalPolicyError,
    runtime_policy_snapshot, external_decision, require_external,
)

__version__ = "0.4.2"
TABLE_CONTRACT_VERSION = "1.0"


def static_asset(name: str):
    """Return an importlib.resources Traversable to a bundled offline asset.

    Use importlib.resources.as_file(...) when an actual filesystem path is needed.
    """
    if name not in {"table_view.mjs", "table_component.mjs", "table_exports.mjs", "matrix_editor.mjs", "matrix_inspector.mjs", "matrix_workbench.mjs", "hierarchical_matrix_viewer.mjs", "hierarchical_child_matrix_viewer.mjs", "hierarchical_projection_viewer.mjs", "hierarchical_matrix_viewer.css", "table.css", "matrix.css", "readonly_matrix.css", "readonly_matrix.mjs", "plot_adapter.mjs", "graph_adapter.mjs", "hierarchy_adapter.mjs", "interactive_graph_view.mjs", "interactive_graph_view.css", "lab_workflow_rail.mjs", "lab_workflow_rail.css"}:
        raise ValueError("Unknown PAH_Shared static asset")
    return files("pah_shared").joinpath("static", name)


__all__ = [
    "RUNTIME_POLICY_CONTRACT_VERSION", "ExternalPolicyError",
    "runtime_policy_snapshot", "external_decision", "require_external",
    "TABLE_CONTRACT_VERSION", "TableContractError", "select_view",
    "static_asset", "validate_snapshot", "__version__",
    "HIERARCHICAL_DATAMATRIX_SCHEMA", "HIERARCHICAL_NODE_KINDS",
    "HierarchicalMatrixContractError", "validate_hierarchical_matrix",
    "hierarchical_node_path",
    "HIERARCHICAL_CHILDREN_REQUEST_SCHEMA", "HIERARCHICAL_CHILDREN_PAGE_SCHEMA",
    "HierarchicalNavigationError", "HierarchicalMatrixNavigator",
    "HIERARCHICAL_CHILD_MATRIX_SCHEMA", "make_hierarchical_child_matrix",
    "locate_hierarchical_child_cell",
    "HIERARCHICAL_PROJECTION_PLAN_SCHEMA", "validate_hierarchical_projection_plan",
    "make_hierarchical_projected_child_matrix", "locate_hierarchical_projected_cell",
    "HIERARCHICAL_EXTRACTION_SCHEMA", "make_hierarchical_extraction",
    "validate_hierarchical_extraction",
    "HIERARCHICAL_SELECTION_SCHEMA", "HIERARCHICAL_SELECTION_PREVIEW_SCHEMA",
    "validate_hierarchical_selection", "canonical_selection_paths",
    "MATRIX_NULL_ENCODING_SCHEMA", "matrix_null_encoding",
    "encode_matrix_value", "decode_matrix_delimited_records",
    "MATRIX_WORKBENCH_PREVIEW_SCHEMA", "MATRIX_EXPORT_SCHEMA",
    "matrix_workbench_preview", "matrix_workbench_export",
    "MATRIX_COLUMN_PROFILE_SCHEMA", "matrix_column_profile",
    "MATRIX_PLAN_SCHEMA", "MATRIX_EXTRACTION_SCHEMA", "profile_matrix_columns",
    "grouped_matrix_columns", "matrix_extraction_plan", "extract_matrix",
    "MATRIX_TRANSFORM_PLAN_SCHEMA", "MATRIX_TRANSFORM_PREVIEW_SCHEMA",
    "MATRIX_TRANSFORM_EXTRACTION_SCHEMA", "preview_matrix_transformations",
    "matrix_transformation_plan", "extract_transformed_matrix",
]
