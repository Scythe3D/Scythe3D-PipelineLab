# Architecture

PipelineLab is a local-first client/server application.

## Frontend

- React 18 + TypeScript + Vite.
- React Router for `/`, `/datasets`, `/datasets/:datasetId`, `/pipelines`, and `/pipelines/:pipelineId`.
- Light teal design system defined in `frontend/src/styles/global.css` and `frontend/src/styles/pipeline.css`.
- API access is centralized in `frontend/src/services/api.ts`.
- The pipeline editor uses React Flow for the canvas and provides an accessible node-list alternative.

## Backend

- FastAPI application in `backend/app`.
- SQLite persistence through SQLAlchemy.
- Dataset import service parses CSV/XLSX with pandas/openpyxl, validates limits, normalizes headers, fingerprints files, and stores immutable copies under `backend/data`.
- Pipeline graph schema, node registry, handlers, DAG validation, and dry-run validation live under `backend/app/pipeline`.
- Pipeline execution runs in an isolated Python worker subprocess (`app.pipeline.worker`) that never touches SQLite directly.
- The API process owns run records, dataset fingerprint verification, process supervision, timeout/cancellation, staging, atomic artifact commits, and artifact downloads.
- Health endpoint: `GET /api/health`.
- Dataset endpoints under `/api/datasets`.
- Pipeline endpoints under `/api/pipelines`; run endpoints under `/api/pipelines/{id}/runs` and `/api/runs`.

## Data flow

1. User uploads a CSV/XLSX file through the React UI.
2. FastAPI streams the upload to a temporary file with a size limit.
3. The dataset service parses the file, validates row/column limits, normalizes column names, computes warnings, inferred column details, bounded preview rows, and a SHA-256 fingerprint.
4. The original bytes are copied into immutable storage and metadata is committed to SQLite.
5. The user builds a versioned pipeline graph and saves it.
6. Running a pipeline snapshots the exact graph, verifies dataset fingerprints, writes a job file, and launches a worker subprocess.
7. The worker executes nodes in deterministic topological order, writes bounded previews/metrics to `result.json`, and writes export artifacts only into a staging directory.
8. The API commits artifacts atomically only for successful runs; failed, cancelled, timed-out, or interrupted runs leave no partial artifacts.

## Current boundaries

Milestone 3 implements the approved local execution model. Workloads remain bounded in-memory pandas jobs constrained by configured row/column/memory/artifact budgets; there is no distributed execution or cloud offload.
