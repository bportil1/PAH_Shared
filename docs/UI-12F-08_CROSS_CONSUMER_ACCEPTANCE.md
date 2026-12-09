# UI-12F-08 — Cross-consumer acceptance

Status: runner delivered; source-level regression completed with skips; installed
and live acceptance remain open. HSQA_DBN integration is explicitly deferred to
its separate redesign. No HSQA_DBN files or runtime are needed for this runner.

## Scope and ownership

This gate covers the standalone PAH_Shared, Project_Assistant_Host, ML_Lab,
pyPIQUE and Code_Repository_Cataloguer repositories through UI-12F-06. It does not
migrate further graph/table consumers, retire Classic, rewrite scientific services,
install dependencies, launch applications, start jobs, update repositories, or
modify installed module directories. The source test runner is not a sandbox:
run trusted local checkout tests only, with existing local dependencies.

The shared package has retained version 0.4.0 across multiple UI-12 patches. A
version string does not demonstrate renderer parity. The runner uses the public
`static_asset()` API under each explicitly selected interpreter in isolated Python
mode, from a temporary working directory, and compares SHA-256 hashes of the six
required graph/table assets to the canonical standalone source. Source tests
separately use explicit source imports and the same shared JS file in all consumers.
Neither source tests nor a matching set of installed asset hashes proves that a
running host is using that interpreter or that a browser has loaded those assets.

## Run locally

All five repositories must be direct children of the selected cluster directory,
with the canonical standalone names. Apply prior UI-12 patches before acceptance.
The default interpreter is the corresponding checkout's `.venv/bin/python` (Windows:
`.venv/Scripts/python.exe`). Override any role explicitly if using other environments;
use the interpreter actually selected by PAH/module launchers for hosted acceptance.
The shared checkout may also use a separately chosen test interpreter. No interpreter
is installed or silently substituted in installed-parity mode.

```bash
cd ~/cluster/Project_Assistant_Host
python3 scripts/ui12_cross_consumer_acceptance.py --cluster ~/cluster --report ~/ui12-acceptance.json
```

Optional source-only diagnostic (installed parity is always incomplete):

```bash
python3 scripts/ui12_cross_consumer_acceptance.py --cluster ~/cluster --source-only --report ~/ui12-source-acceptance.json
```

Interpreter roles are `shared`, `host`, `ml`, `pypique`, `code`. Example override:
`--python shared=/absolute/path/to/venv/bin/python`. Add `--browser` to explicitly
run the existing shared-browser acceptance suite; local Chromium and Playwright
must already be present. No browser is started by default. The report path must be
new, outside all source checkouts. JSON contains check statuses, counts and hashes,
not raw test logs, source data or environment settings. For failed groups, rerun the
corresponding tests listed in the script directly to inspect local diagnostics.
Exit codes: 0 = selected automated checks pass; 1 = failed check; 2 = incomplete
or skipped checks (also argparse usage errors). Full acceptance is always reported
separately as false until independently established; the runner cannot certify it.

## Source regression evidence

Reconstructed from the supplied PAH_Shared-main(3), Project_Assistant_Host-main(9),
ML_Lab-main(9), pyPIQUE-main(8) and Code_Repository_Cataloguer-main(5) snapshots,
with their delivered UI-12 patches applied in sequence. ML_Lab is the December 4
snapshot plus its two UI-12 integration patches, not a claim about newer work.
All five Node groups passed against the same UI-12F-04A shared renderer.

| Repository | Python passed | Python skipped | Node passed |
|---|---:|---:|---:|
| PAH_Shared | 35 | 0 | 51 |
| Project_Assistant_Host | 65 | 13 | 4 |
| ML_Lab | 22 | 2 | 4 |
| pyPIQUE | 19 | 0 | 10 |
| Code Analyzer | 6 | 2 | 8 |
| Total | 147 | 17 | 77 |

Zero failures in the selected source test groups. Flask is unavailable in the
validation environment; HTTP tests remain skipped. Counts are test executions,
not unique cases; some Python tests invoke Node tests. Five additional runner
unit tests pass, including an isolated disposable venv fixture demonstrating
stale-byte detection even with an unchanged version. Real installed-package
parity and live browser/host acceptance remain unverified. Browser tests were
not attempted in this run (prior loopback policy blocker).

## Manual/live acceptance gate (not performed by runner)

Use existing disposable test projects/artifacts, no production data changes.

- Host: use the existing `scripts/ui10_live_acceptance.py --help` to select the
  documented read-only loopback acceptance options. Verify two distinct workspace
  pages and explicit project/instance routing, jobs/history and published artifact
  isolation. Exercise two separate host processes where already available.
- Each consumer: independently start it using its documented local launch workflow,
  then open it through PAH. Confirm the served graph/CSS bytes match the expected
  source hashes, including browser cache refresh. Check two independent instances
  for selection/state isolation. Do not claim shared physical project files are isolated.
- ML_Lab: inspect association, primary structure, sandbox; check complete source
  matrix/report, threshold, hierarchy overlays, candidate-to-original selection,
  primary full-workspace window, cleanup and progressive coverage.
- pyPIQUE: compare Classic and shared preview on Standard, MI-informed and
  probabilistic graphs; check selected metric/missing values, zero/sign, layer
  order, source path, edge annotations and original evidence exports. Tier-band
  and exact visual parity remain open; retain Classic as default.
- Code Analyzer: compare all five lenses; check signed Call Path, parallel evidence,
  stale selection rejection, original source inspection, owner exports and
  fallback. Manual node dragging, direct-neighbor emphasis and non-call lens
  selection policies remain open; retain Classic as default.
- Shared graph: verify zoom/fit, progressive rendering and complete-versus-viewport
  coverage, native fullscreen, detach/return, keyboard focus, real SVG/PNG downloads
  and cancellation. Check actual large-graph responsiveness without introducing
  source-count caps. No synthetic DOM test substitutes for native interaction.
- Record pass/fail/blocked against the precise environment and versions. Preserve
  scientific ownership and original data; do not remove fallbacks merely because
  a source test passed.

## Roadmap delta

- UI-12F-08: acceptance runner delivered; selected source regression completed
  with skips; installed and live acceptance pending. UI-12 implementation phase
  may move on, but do not mark the entire parity gate accepted.
- UI-12F-07: HSQA_DBN deferred independently; not a blocker for other consumers.
- UI-13 onward: resume the approved PAH roadmap, not additional HSQA_DBN changes.
- LT-01: full ecosystem module/submodule synchronization remains deferred;
  canonical ownership and per-consumer parity remain prerequisites. This document
  is a delta, not an overwrite of the Universal Roadmap or completed-work ledger.
