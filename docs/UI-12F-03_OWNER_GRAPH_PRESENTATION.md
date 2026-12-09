# UI-12F-03A — Owner-defined graph presentation

Requires UI-12A, C, D and E. Additive `pah-shared.graph-view@1` fields, not a new scientific schema or a second renderer. Existing input without these fields is unchanged.

- `display.group_order`: optional array listing every supplied group exactly once. Applies to layer layout, overview and paged layer layout. Recorded/circular coordinates keep their existing meaning.
- Node `presentation`: optional `value_text`, `tooltip` strings; `fill`, `stroke` six-digit hex colors; `matched`, `muted` booleans. Matched/selected/traced nodes are not muted by a layer filter; unrelated trace nodes remain dimmed.
- Edge `presentation`: optional `annotation`, `default_annotation`, `tooltip` strings; `stroke` six-digit hex color; `dashed` boolean. No HTML, CSS selectors, arbitrary style text or URLs accepted. Owner must supply already formatted presentation text and authoritative overlay metrics separately.
- Mount option `edgeAnnotations` (boolean, default false); viewer `setEdgeAnnotations(boolean)` and `edgeAnnotationsVisible`. Explicit annotation mode hides unrelated trace labels; disabled mode can show owner-specified default annotations. Toggle preserves selection and camera, and retained viewport objects retain their DOM identities. The owner can still provide its own controls.
- Supplied SVG uses the validated palette/annotations, with explicit `edgeAnnotations` option and metadata; workbench full SVG uses the current annotation policy. Viewport export includes computed display properties. All supplied graph records remain available in JSON. No node/edge/annotation count caps introduced.

## Acceptance and roadmap

Node tests include validation, ordered layout, signed and zero annotation text, trace selection, progressive retention, and export structure. Optional Chromium acceptance test covers computed colors and native download. Browser acceptance remains pending until run locally.

UI-12F-03 is incremental parity work; UI-12F-04 must integrate the common workbench into pyPIQUE and verify native browser controls/exports, custom layer bands, edge geometry, inspector selection lifecycle, and source trace styling before changing default renderer. Do not migrate scientific logic or claim pixel equivalence. LT-01 full ecosystem synchronization remains deferred.
