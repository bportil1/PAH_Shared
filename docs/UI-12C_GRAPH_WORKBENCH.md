# UI-12C — Shared interactive graph workbench

**Delivery scope:** PAH_Shared standalone source, additive opt-in presentation API.
Builds on UI-12A's public graph asset repair. UI-12B's PAH asset serving remains
compatible: no new runtime asset paths, package dependencies, or schema versions.
The existing bare graph DOM/API is retained; no consumer is automatically migrated.

## Changes

- Shared toolbar with fit, zoom, context, overview, directed trace and coverage-aware
  previous/next page controls. Owner selection callbacks retain source identities.
- Native fullscreen; explicit same-origin popup moves the same live graph shell.
  Closing or returning restores that shell; owner destruction closes the popup.
- Current viewport SVG export includes resolved presentation styles, a visible
  coverage note and revision/camera/selection metadata. A separate supplied-view
  JSON export retains all validated records and overlay metrics without paging loss.
- Fix direct selection when only one of the existing frame budgets is exceeded;
  correct SVG coordinate conversion for letterboxed fullscreen/detached views.
- Remove the arbitrary 16-metric-per-overlay acceptance ceiling while retaining
  metric type, status, finite-value and identity validation.

## Acceptance gates

Use installed local tooling only; do not fetch dependencies or run public services.

```bash
PYTHONPATH=src python -m pytest -q --ignore=tests/test_ui12c_graph_workbench_browser.py
node --test tests/*.mjs
PYTHONPATH=src python -m pytest -q tests/test_ui12c_graph_workbench_browser.py
```

The browser tests use an existing Chromium and Playwright, a temporary loopback
fixture containing only the two shared assets and synthetic data, and block
non-loopback HTTP requests. They skip if Chromium/Playwright are absent. The
isolated delivery environment's installed Chromium refused the loopback page with
`ERR_BLOCKED_BY_ADMINISTRATOR`; both browser tests were blocked at setup, not
accepted. Do not weaken browser policy to run them. Use an authorized local
browser environment instead. Browser lifecycle, export appearance and each
scientific consumer's actual UI remain acceptance gates.

## Completed-work ledger delta

UI-12C source implementation: shared graph toolbar, viewport and supplied-view
exports, fullscreen/detachment infrastructure, metric count and mixed-budget
selection repairs. Delivery is not live browser acceptance or consumer migration.

## Pending roadmap delta

- UI-12: verify the shared graph workbench in an authorized local browser;
  compare each current consumer source before migrating to the new workbench.
  PNG and whole-graph graphical export, detached owner inspectors, progressive
  large-graph rendering and interaction performance remain open. Existing frame
  budgets are presentation limits, not source acceptance or operation-size caps.
- Preserve remaining UI-13–17, P1 and P2 sequencing.
- **LT-01 (deferred): Full ecosystem module/submodule synchronization.** Audit all
  UI and non-UI objects that can and should be shared; select canonical owners
  (PAH_Shared for generic infrastructure, ML_Lab where appropriate for scientific
  tooling); migrate compatible consumers with parity/regression tests and remove
  justified duplication. Preserve independent standalone operation, domain-specific
  behavior and artifact boundaries. Do not force incompatible implementations into
  common abstractions or expand the immediate sprint into the full LT-01 program.

These are mergeable deltas, not edits to the canonical Universal Roadmap and
ledgers, which were not included in the current source snapshots.
