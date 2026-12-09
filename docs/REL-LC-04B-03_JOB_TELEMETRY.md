# Host-independent job telemetry producer

`pah_shared.job_telemetry.exchange` provides the existing local snapshot producer API without requiring Project Assistant Host. Monitoring is opt-in via `PAH_JOB_MONITOR_DIR` or `monitor_directory`. Existing `begin`, `note`, `heartbeat`, `finish`, `request_cancellation`, `job_scope`, `observed` and `publisher` calls preserve the version-1 snapshot contract and bounded observation semantics. Producer cancellation requests are observations only; nothing here cancels, launches, or supervises scientific processes.

PAH retains job readers, aggregation, history and process/session ownership. This package does not ship a top-level `pah_jobs` compatibility module. Updated applications retain optional telemetry when neither implementation is installed. Child monitor environment construction preserves an explicitly scoped monitor location without injecting PAH source via PYTHONPATH. No new package dependencies.

Run `PYTHONPATH=src python -m pytest -q tests/test_job_telemetry.py` to check opt-in publication, nested job identity, exception propagation and child monitor environment handling. Actual runtime and installed revision checks remain host acceptance requirements.
