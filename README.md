# PAH_Shared

**Offline scientific presentation components and contracts**  
**Version:** 0.4.2 · **Python:** 3.10+\
**Prepared & authored by:** **Bryan Portillo** (documentation)

PAH_Shared is a standalone, host-independent Python and browser library for rendering scientific results consistently across research applications. Its Python table-contract validator and locally packaged JavaScript/CSS components can be used without launching PAH, a scientific engine, or a separate server. The consuming application owns the data, the scientific meaning of values, write permissions, and persistence.

## What it provides

| Component | Public capability |
| --- | --- |
| Read-only tables | Validated snapshots, sorting, search/filtering, paging, cell activation, and CSV/TeX/SVG/PNG exports |
| Editable matrices | Page loading, keyboard navigation, clipboard handling, draft editing, undo/redo, and consumer-authorized saves |
| Scientific plots | Validated plot models and local SVG rendering |
| Graphs and hierarchy | Validated graph/hierarchy models, SVG/DOM rendering, and an interactive graph view with navigation and inspection |
| Read-only matrix | Browser styling and supporting read-only matrix representation |
| Runtime policy contract | Read-only PAH external permission checks for owner-controlled external operations |
| Local distribution | A Python package that includes its `.mjs` and `.css` assets for offline use |

**Interface boundary:** PAH_Shared does not conduct training, calculate scientific conclusions, manage repositories, or store research data. A consumer supplies validated snapshots and implements any writes or expensive full-data queries.

## Quick start

Install from a standalone checkout using a Python environment with the required local build tools:

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --no-build-isolation -e .
```

The core Python table API is available immediately:

```python
from pah_shared import select_view

snapshot = {
    "schema_version": "1.0",
    "data_scope": "complete",
    "source": {"owner": "example", "artifact_id": "run-001", "revision": "1"},
    "columns": [
        {"id": "sample", "title": "Sample", "kind": "text"},
        {"id": "score", "title": "Score", "kind": "number"},
    ],
    "rows": [{"id": "row-1", "values": {"sample": "A", "score": 0.125}}],
    "view": {"page": {"index": 0, "size": 50}},
}
page = select_view(snapshot, scope="current_page")
```

For a standalone, no-CDN table demonstration, serve the repository locally:

```bash
python3 -m http.server 8765 --bind 127.0.0.1
```

Open `http://127.0.0.1:8765/examples/table.html`.

## Standalone versus PAH-hosted use

PAH_Shared **does not require PAH**. ML_Lab, pyPIQUE, HSQA_DBN, Code Analyzer, and PAH itself can use the shared presentation contracts as local consumers. PAH adds centralized workspace and process orchestration to supported applications; it does not change the owner of their data or make PAH_Shared into a scientific engine.

For detailed contracts and consumer integration guidance, see [USER_MANUAL.md](USER_MANUAL.md). For installation and offline wheels, see [INSTALL.md](INSTALL.md).

## Attribution and technical lineage

This release documentation is prepared and authored by **Bryan Portillo**. The shared interactive graph implementation adapts some graphical interaction techniques from prior pyPIQUE source; the relationship and original-source attribution must remain accurate. PAH_Shared does not claim ownership of prior frameworks or scientific methods through its presentation interfaces.

*PAH_Shared documentation · Release-facing overview*

### Reusable Lab Workflow Rail (LCF-01)

Load `lab_workflow_rail.css` and import `mountLabWorkflowRail` from the packaged
`lab_workflow_rail.mjs` resource using `static_asset`. Mount into a caller-owned
`aside` within a `.lab-mode` layout; set `--lab-layout-height` if needed. The
controller accepts display-only step descriptors, selected/recommended IDs,
selection/refresh/collapse callbacks, and optional DOM IDs. `render` updates
the rail; `setCollapsed` synchronizes it with owner state; `destroy` releases
listeners and permits remounting. The consumer owns status semantics, domain
configuration, workspace state, launches, artifact handling and callbacks.
No network or PAH runtime is required. See the browser acceptance test for
a second, independent Lab configuration.
