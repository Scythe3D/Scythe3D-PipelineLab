# Security and data handling

- PipelineLab is local-first and binds to `127.0.0.1` by default.
- No telemetry, paid APIs, cloud storage, or mandatory accounts are used.
- Uploaded files are streamed to temporary storage with a configured byte limit.
- Datasets are stored under `backend/data/datasets/<id>/` and fingerprinted with SHA-256.
- Column headers are normalized deterministically; normalization warnings are surfaced rather than hidden.
- Uploads are limited by `PIPELINELAB_MAX_UPLOAD_SIZE_BYTES`; datasets are limited by row/column settings.
- Security headers and request IDs are added by backend middleware.
- Pipeline graphs use strict schemas and an allowlisted node/derived-column set. There is no arbitrary code execution, eval, exec, formula engine, or unrestricted expression evaluation.
- Execution runs in an isolated Python worker subprocess that does not access SQLite. The API verifies dataset SHA-256 fingerprints before launching work and stores exact graph/settings/binding snapshots for reproducibility.
- Runs are coordinated one-heavy-run-at-a-time, bounded by timeout and artifact budgets, staged before commit, and cancelled/timed-out process trees are terminated. Failed, cancelled, timed-out, or interrupted runs do not commit partial artifacts.

This milestone implements local subprocess isolation for pipeline execution. It is not a sandbox for untrusted multi-tenant code; it is a local developer tool with constrained node handlers and resource budgets.
