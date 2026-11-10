# P5-20 — Six-repository offline integration readiness

This first increment **does not authorize migration sign-off or legacy retirement**.
It verifies availability of local migration checkpoints and optionally runs a
small selected set of tests. It does not start PAH, launch browsers, download
packages, compare numerical scientific outputs, or change source code. Explicitly running tests may create local pytest caches.

Run from the PAH_Shared checkout, specifying explicit checkout paths:

```sh
python tools/p5_20_integration_readiness.py \
  --shared /path/to/PAH_Shared --pah /path/to/PAH \
  --pypique /path/to/pyPIQUE --hsqa /path/to/HSQA_DBN \
  --ml-lab /path/to/ML_Lab --code-analyzer /path/to/Code_Analyzer \
  --run-tests --report /tmp/p5_20_readiness.json
```

Without `--run-tests`, presence is marked `PRESENT_NOT_VERIFIED` and tests
`NOT_RUN`. Even when all local tests pass, hosted/browser parity, scientific
numeric parity, cross-project selection in live sessions, real SAT provider
availability, crash durability, and legacy retirement remain **unverified**.

Use module-local Python/Node environments with dependencies already installed.
The runner sets `PIP_NO_INDEX=1` and performs no installation or network access.
It does not read, copy or transmit scientific datasets. Explicit roots are
mandatory: it never guesses repository locations, and absent fixtures fail.

## Outstanding P5-20 gates

- PAH hosted launch and independent standalone module launch
- Workspace identity switching, project isolation, and job monitoring
- pyPIQUE real SAT finding to read-only source navigation via PAH and Code Analyzer
- HSQA_DBN/pyPIQUE numerical parity, MI/probabilistic network semantics
- ML_Lab XML UI and catalog refresh in Flask/browser, legacy C1–C7 parity
- PAH_Shared graph/plot/tree visual interaction and accessibility smoke
- Durable storage authority, cache rebuild, rollback and legacy retirement review

A test failure is not proof of a scientific regression; it is a blocker to sign-off
until investigated. No legacy paths are removed by this patch.
