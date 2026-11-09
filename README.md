# PAH_Shared

**P5-02 — Offline scientific interface foundation (v0.1.0).**

PAH_Shared is a separately versioned, standalone presentation library shared by
PAH, pyPIQUE, HSQA_DBN, ML_Lab, and Code Analyzer. It has **no dependency on PAH**,
scientific engines, databases, networks, Flask, Dash, or a running server.

> **Scope:** P5-02 establishes the local package, neutral read-only table baseline,
> and a cross-language **table view-model contract**. It does **not** migrate a
> consumer, render a full matrix editor, or implement CSV/PNG/SVG/TeX exports.
> Those are P5-03 (exports/pilot), P5-04 (editable matrix adoption) and P5-17
> (plots/graphs/hierarchy adapters). No existing module behavior is changed.

## Package contents

- `pah_shared.table_view` — Python validation and view selection, stdlib only.
- `pah_shared/static/table_view.mjs` — matching browser/Node API plus a minimal,
  accessible, read-only DOM table renderer. Zero external requests or JS build.
- `pah_shared/static/table.css` — neutral scientific styling, no PAH branding,
  global reset, dependencies, or app layout assumptions.
- `docs/TABLE_VIEW_CONTRACT_V1.md` — normative semantics including the critical
  distinction between a **complete snapshot** and a **server page window**.
- `docs/ADOPTION_AND_PRESERVATION.md` — optional/pinned adoption, fallbacks and
  the future export and edit boundaries.
- `tests/` — Python and Node contract tests, with one shared fixture.

## Local development and validation

From this repository (with local Python and Node installed):

```sh
PYTHONPATH=src python -m pytest -q tests/test_table_view.py
node tests/test_table_view.mjs
python tools/check_parity.py
```

To build an offline wheel using locally installed setuptools, without network
access:

```sh
python -m pip wheel --no-index --no-deps --no-build-isolation -w dist .
```

The wheel carries the `.mjs` and `.css` files for offline embedding. You can
copy the bundled assets into a module's own served static directory or serve
them from an explicitly registered **local** static route; PAH_Shared itself
must not open ports, assume a shared process, or load CDNs. Consumers can pin
`pah-shared==0.1.0` and retain their native UI fallback during adoption.

## Small API example

```python
from pah_shared import select_view

snapshot = {
    "schema_version": "1.0",
    "data_scope": "complete",
    "source": {"owner": "my_module", "artifact_id": "run-42/results", "revision": "1"},
    "columns": [
        {"id": "name", "title": "Name", "kind": "text"},
        {"id": "score", "title": "Score", "kind": "number"},
    ],
    "rows": [{"id": "a", "values": {"name": "Test", "score": 0.125}}],
    "view": {"page": {"index": 0, "size": 50}},
}

page = select_view(snapshot, scope="current_page")
all_displayed_data = select_view(snapshot, scope="all_matching")
```

Equivalent browser API:

```js
import { selectView, renderReadOnlyTable } from './table_view.mjs';
const page = selectView(snapshot, {scope: 'current_page'});
renderReadOnlyTable(document.getElementById('results'), snapshot);
```

See `examples/table.html` for a no-CDN example. Run a **local-only** HTTP
server from this repository to view it in a browser:

```sh
python -m http.server 8765 --bind 127.0.0.1
```

Open `http://127.0.0.1:8765/examples/table.html`.

## Ownership and privacy

PAH_Shared does **not** mutate datasets, determine metric semantics, execute
scientific operations, write SQLite, send requests, or bridge sibling modules.
The owning module provides the data and independently validates any future
requested edits or export queries. No source code or datasets are transmitted
outside the local environment. The source bundle makes no licensing decision
for the user's private repositories.
