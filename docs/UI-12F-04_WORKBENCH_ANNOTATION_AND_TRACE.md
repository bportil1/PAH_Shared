# UI-12F-04A — Shared workbench annotation and trace presentation

## Delivered

- Opt-in `showEdgeAnnotationControl` on `mountInteractiveGraphWorkbench`; the
  control lives with the viewer, including in a live detached window. Existing
  workbench consumers retain their current toolbar unless they opt in.
- Workbench frame callbacks include current `selection` and `edge_annotations`
  in addition to actual coverage and camera, including paged edge selection.
- Both paged and progressive edges expose `data-trace-member`. Trace styling
  emphasizes recorded trace membership without replacing owner-defined colors.
- Tests for annotation synchronization, exact trace membership, overview clearing,
  cleanup, and a local Chromium detached-window acceptance case.

## Validation / limitations

Shared non-browser Python suite: 75 passed. Node suite: 65 passed. New native
Chromium case was blocked at loopback navigation (`ERR_BLOCKED_BY_ADMINISTRATOR`);
no bypass, downloads or remote services were attempted. Actual popup, fullscreen,
CSS and graphical download acceptance remain outstanding. No application-specific
calculation is in this patch. Tier bands, owner-defined legends and other visual
parity differences remain separate future work; no exact Classic layout parity is claimed.

## Roadmap delta

UI-12F-04A delivered, native acceptance pending. UI-12F-04B integrates pyPIQUE.
LT-01 full module/submodule synchronization remains long-term and incremental;
no unrelated consumer is migrated by this patch.
