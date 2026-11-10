# P5-17 — Offline cross-module contract acceptance

## Scope and guarantees

`node --test tests/test_p5_17_contract_acceptance.mjs` checks representative
consumer-boundary payloads for HSQA_DBN training trajectories, pyPIQUE MI
association networks, Code Analyzer directed call networks, and ML_Lab XML
hierarchies. These are *contract examples*, not captured golden outputs or
proof that a producer emits the example unchanged. Input objects are immutable
under validation, and invalid values are rejected rather than coerced.

Run `python tools/p5_17_acceptance.py --hsqa /path/to/HSQA_DBN
--pypique /path/to/pyPIQUE --code-analyzer /path/to/Code_Repository_Cataloguer
--ml-lab /path/to/ML_Lab` from this `PAH_Shared` checkout to execute the
consumer contract tests **and each module's opt-in pilot tests**. Test dependencies
must be installed locally. Exit 0 requires all selected tests to return 0;
missing paths, missing programs, missing dependencies, test failures, and
unexpected skips or uncollected tests must be reviewed from pytest's output.
The runner never installs dependencies or accesses the network.

### Scientific authority retained by modules

- HSQA_DBN: raw versus averaged traces, axes, uncertainty bands, scientific units.
- pyPIQUE: MI/reporting versus probabilistic graph role, weights, metadata,
  interactive scenario propagation and probability semantics.
- Code Analyzer: source-location evidence, AST call semantics, qualified IDs,
  and authoritative edge provenance.
- ML_Lab: XML source fingerprint, canonical QName paths, optionality,
  cardinality, extraction recipes and full structured results.

None of those domain semantics are validated by a shared renderer. In
particular, the shared graph contract drops scientific weights and source
provenance on purpose: its projection is **presentation only**, never an
interchange format for recomputing or persisting scientific results.

## Explicit remaining acceptance gates

1. Exercise actual producer-produced payloads with the shared browser renderer,
   verify appearance, labels, direction and ordering in hosted and standalone modes.
2. Verify no fallback silently loses unsupported data (uncertainty bands,
   categorical axes, long XML path IDs, extra graph fields).
3. Verify rollback to the existing Plotly/Dash/graph/XML explorer UI with
   no changes to scientific algorithms, SQLite owners, and old routes.
4. Measure representative large-plot/graph/hierarchy costs and browser responsiveness.

Passing this suite is *offline contract acceptance*, not P5-17 hosted sign-off
or completion of P5-20 cross-repository integration.
