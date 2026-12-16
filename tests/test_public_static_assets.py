"""UI-12: the public resource accessor must expose the packaged graph pair."""
from importlib.resources import files

import pytest

from pah_shared import static_asset


@pytest.mark.parametrize("name", [
    "table.css", "table_view.mjs", "table_component.mjs", "table_exports.mjs",
    "matrix.css", "matrix_editor.mjs", "matrix_inspector.mjs", "matrix_workbench.mjs", "readonly_matrix.css", "readonly_matrix.mjs", "plot_adapter.mjs",
    "graph_adapter.mjs", "hierarchy_adapter.mjs",
    "interactive_graph_view.mjs", "interactive_graph_view.css",
    "lab_workflow_rail.mjs", "lab_workflow_rail.css",
])
def test_public_assets_are_packaged_and_readable(name):
    resource = static_asset(name)
    assert resource.is_file()
    assert resource.read_bytes()
    assert resource.read_bytes() == files("pah_shared").joinpath("static", name).read_bytes()


@pytest.mark.parametrize("name", ["../__init__.py", "static/table.css", "/table.css",
                                    "unknown.mjs", "interactive_graph_view.js"])
def test_public_accessor_rejects_non_assets(name):
    with pytest.raises(ValueError):
        static_asset(name)
