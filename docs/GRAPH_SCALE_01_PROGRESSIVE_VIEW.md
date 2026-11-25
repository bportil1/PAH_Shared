# GRAPH-SCALE-01 — No fixed source graph totals

`pah-shared.graph-view@1` validates complete source data without fixed node,
edge, display-group or source-label length rejection. Source scope and coverage
must still be honest and traceable, and node/edge IDs must remain unique.

The interactive viewer intentionally renders a bounded number of DOM elements
per frame, switching automatically to labelled overview/group pages or edge
pages. Pagination is an interaction and resource-management detail, *not*
subsampling of the graph dataset. `nextPage` / `previousPage` traverse the
available page summaries, while `select` can navigate directly to an original
node. The owner should expose those buttons and record search controls.

Large source data still requires client/server RAM and may require a future
streaming/paged transport for extremely large datasets. The graph-contract
upgrade does not authorize infinite allocations or change inference behavior.
The separate static `hierarchy@1` contract accepts large inputs but its DOM
render method is eager: consumers should prefer progressive graph viewing for
large hierarchies.
