# P5-20 — Hosted and browser acceptance (offline, opt-in)

The local HTTP smoke tool is **not** a full browser test runner. It never starts
services, downloads dependencies, follows redirects, uses proxies, or sends
credentials/cookies. By default it validates configuration without making HTTP
requests. With `--probe`, it sends only GET requests to explicitly provided
`http://127.0.0.1:PORT` or `http://[::1]:PORT` endpoints. Choose known-safe,
read-only endpoints; do **not** supply state-changing GET routes.

Create a local JSON file outside the repository:

```json
{
  "schema": "pah.p5-20-hosted-smoke@1",
  "checks": [
    {"id": "pah_home", "url": "http://127.0.0.1:8000/", "expected_status": 200, "content_type": "text/html"}
  ]
}
```

Validate without network access:

```sh
python tools/p5_20_hosted_smoke.py --manifest /tmp/p520-hosted.json
```

Only when your local PAH server is running and the listed routes are known-safe:

```sh
python tools/p5_20_hosted_smoke.py --manifest /tmp/p520-hosted.json --probe --report /tmp/p520-hosted-report.json
```

A probe can establish only that the nominated local HTTP endpoint responded
with the expected 2xx status and MIME type. It does not prove correct rendering,
security authorization, workspace switching, or browser interaction. A missing
server is **UNVERIFIED**, not a passing test. Reports exclude response bodies,
secrets, session cookies, and source-code content.

## Manual/hosted gates — require evidence before sign-off

1. PAH host startup and standalone startup of each active module.
2. Switch between two projects; verify hosted context, selection invalidation,
   per-project results and job isolation (including restart and cancel states).
3. Open a *new* pyPIQUE SAT finding with scan-time source SHA-256 in PAH's
   read-only source preview; stale source, historical no-hash findings, and a
   cross-project locator must be rejected.
4. Confirm Code Analyzer source inspection is nonmutating and its editor remains
   a separate explicitly authorized operation.
5. Compare HSQA_DBN Plotly and optional shared plot on representative data,
   including unsupported uncertainty-band rejection.
6. Compare pyPIQUE MI reporting and probabilistic backing graphs; verify no
   inadvertent MI/PMI changes or editable probabilistic backing view.
7. Exercise ML_Lab C1–C7 XML extraction beside the new typed preview, full
   materialization, catalog rebuild and navigation on a representative project.
8. Inspect plot/graph/hierarchy rendering, accessibility, selection and legacy
   fallbacks in an actual browser; check missing shared-library dependencies.
9. Check host producer-owned job observation without false completion or resume.
10. Smoke deferred Document Workbench, Reference Manager, and Research Search
    for accidental host regressions, without migrating their stores.

**No legacy retirement is authorized** by this runner, by a healthy HTTP status,
or by an unsubstantiated manual checklist. Maintain screenshots/logs and
reproducible input identities privately with explicit environment and version
information. Scientific numerical parity requires separate reference/candidate
artifacts and documented tolerances.
