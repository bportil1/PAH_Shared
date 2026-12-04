# WCS-07 — Shared read-only scientific matrices

The additive `readonly_matrix.css` asset is deliberately separate from the editable
matrix component. Consumers use `pah-readonly-matrix-scroll` on a keyboard-focusable
scroll region and `pah-readonly-matrix` on a semantic table. Put full axis labels
in `pah-matrix-label` spans with the full canonical label in the enclosing header's
`title`. Numeric cells use `data-strength` 0–4 (relative **display** magnitude),
optional `data-matrix-palette="blue"`, and `data-matrix-state="diagonal"` or
`"unavailable"` when applicable. Place values in `pah-matrix-value` anchors,
buttons or spans. The foreground is paired with the opaque background for every
state; CSS is scoped, including hover, visited and keyboard focus styling.
The default white/ink state is a real zero or uncolored measurement, not missing.

Sticky axes, bounded wrapped headers and a scroll viewport preserve every row and
column. Very long labels can be visually clipped; the entire label is still in the
DOM and title. Applications can configure label widths via CSS custom properties
on the viewport. The stylesheet never sorts, filters, samples or computes values;
consumers own identity, values, callbacks, legends and exports. Matrix virtualization
and interactive resizing are deferred; full rendering still costs O(n²) cells.

Serve this exact asset from the installed package with a fixed allowlist. Reinstall
from the updated standalone source even if the installed version is already 0.4.0.
