# P5-20 — Offline scientific snapshot parity

This is a **read-only recorded-output comparison**, not a re-execution of HSQA_DBN, pyPIQUE, or ML_Lab, and not a claim of scientific or browser equivalence. Module owners generate reference and candidate JSON snapshots using the same known input, fixed seed where applicable, model parameters, split, and metric definitions. Recording those controls is their responsibility; the comparison cannot infer them. Do not retire a legacy path from a passing snapshot check.

Run locally:

```sh
python tools/p5_20_numerical_parity.py --manifest /absolute/path/parity_manifest.json --report /absolute/path/parity_report.json
```

Manifest format (`pah.p5-20-parity-manifest@1`):

```json
{
  "schema": "pah.p5-20-parity-manifest@1",
  "comparisons": [
    {
      "id": "training-trajectory-trial-0",
      "module": "hsqa_dbn",
      "root": "/absolute/path/to/local/fixtures",
      "reference": "baseline/trial0.json",
      "candidate": "candidate/trial0.json",
      "reference_sha256": "64 lowercase hexadecimal characters of the baseline file",
      "atol": 1e-8,
      "rtol": 1e-6
    }
  ]
}
```

Modules are `hsqa_dbn`, `pypique`, or `ml_lab`. Each `id` must be distinct within its module. The optional `candidate_sha256` pins candidate bytes too. Comparison checks exact object keys, array lengths/order, scalar types (booleans are not numbers), and exact nonnumerical values. Numeric scalars pass if `abs(candidate-reference) <= atol + rtol*abs(reference)`; NaN/Infinity are rejected. Report includes both file digests, comparison counts, maximum numeric error, and up to ten mismatch paths. No reordering, alignment, interpolation, aggregation, or normalization is attempted.

File paths must be relative to a declared existing root and contain no traversal or symlinks. Files are bounded to 16 MiB, JSON tree traversal is bounded to 500,000 values and 64 levels; existing files are never modified. Checks are *advisory*, not descriptor-safe against hostile concurrent filesystem writers. Invoke only against controlled local fixtures.

A passing report uses `SNAPSHOT_PARITY_PASS_LIVE_UNVERIFIED` and always sets `live_scientific_parity=UNVERIFIED`, `hosted_browser=UNVERIFIED`, and `legacy_retirement_authorized=false`. Real parity still requires the module teams' native numerical/semantic checks and complete dataset/experiment provenance. For stochastic results, do not choose tolerances only to make a comparison pass; document a scientifically justified tolerance independently.
