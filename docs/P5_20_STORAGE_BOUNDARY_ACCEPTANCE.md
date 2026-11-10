# P5-20 — Explicit, read-only storage boundary acceptance

The runner gains optional `--storage-manifest /absolute/path/manifest.json`.
It checks declared project-local SQLite files and SHA-256-addressed artifact
files, rejects symlinks and shared file identities across projects, and verifies
module-owner declarations. It never crawls project roots or opens a SQLite
connection and does not modify data. It does **not** validate database schemas,
contents, session authorization, or scientific numerical equivalence.

Example manifest (use **real existing** files and their SHA-256 values):

```json
{
  "schema": "pah.p5-20-storage-manifest@1",
  "projects": [
    {"id": "project-a", "root": "/absolute/path/to/project-a",
     "stores": [{"owner": "ml_lab", "path": "analysis/ml_lab/experiments.sqlite3"}],
     "artifacts": [{"owner": "ml_lab", "path": "artifacts/example.json",
                    "sha256": "<64-character-lowercase-hex-digest>"}]},
    {"id": "project-b", "root": "/absolute/path/to/project-b",
     "stores": [{"owner": "ml_lab", "path": "analysis/ml_lab/experiments.sqlite3"}],
     "artifacts": []}
  ]
}
```

Run the standalone auditor using `python tools/p5_20_storage_boundaries.py
--manifest /path/to/manifest.json`. Or append `--storage-manifest` to the
existing six-checkout readiness command. The auditor accepts owners `pah`,
`pypique`, `hsqa`, `ml_lab`, and `code_analyzer`. A manifest is not
self-authenticating: ownership is an assertion to test against your actual
module configuration and published artifact metadata. The scan is
**advisory, not race-proof** and may read a concurrently changing artifact.
Hashes are limited to 128 MiB per artifact. SQLite headers are checked without
opening or migrating the database. A passing report explicitly leaves hosted
isolation and scientific parity `UNVERIFIED` and never authorizes retirement.

The manifest is opt-in because some existing modules do not have SQLite
stores. Include actual owned files, not placeholder paths or guessed stores.
The default readiness run reports storage boundaries as `UNVERIFIED`.
