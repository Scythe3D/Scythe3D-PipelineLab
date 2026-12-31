# PipelineLab

**Live demo:** https://pipelinelab.scythe3d.hackclub.app
**Repository:** https://github.com/Scythe3D/Scythe3D-PipelineLab

## 1. Overview

PipelineLab is a visual data pipeline builder. Import a dataset, assemble a graph of processing nodes on a canvas, execute it, preview real outputs at every node, and export the result — with reproducible, inspectable runs.

## 2. Problem and purpose

Data preparation is usually a chain of repetitive steps: filter rows, pick columns, fix types, deduplicate, aggregate, export. PipelineLab makes that chain visible and repeatable — each run snapshots the exact graph and dataset so results can be audited and reproduced.

## 3. Main features

- Visual pipeline editor with a node palette and connected-node canvas
- Node types: dataset input, column selection, row filtering, sorting, deduplication, transforms/derivations, and export nodes (CSV/XLSX)
- Reproducible runs: exact graph snapshots, semantic graph hashes, engine/app versions, and dataset SHA-256 bindings
- Isolated Python worker subprocesses for execution — workers never touch SQLite directly
- Real timeout and cancellation with process-tree termination, one-heavy-run-at-a-time coordination, and crash/interrupted-run recovery
- Atomic artifact commits — failed or cancelled runs leave no partial outputs
- Accurate bounded previews from actual node outputs, node-level metrics/statuses/errors, run history, and export artifacts
- Multi-user accounts with per-user isolation of datasets, pipelines, and runs

## 4. Technology stack

- **Frontend:** React, TypeScript, Vite, React Flow (node canvas)
- **Backend:** FastAPI, SQLAlchemy, SQLite, pandas
- **Execution:** isolated Python worker subprocesses
- **Auth:** cookie-session accounts (HttpOnly, Secure in production)
- **Tests:** pytest + httpx (backend), Vitest (frontend), Playwright (e2e)

## 5. Architecture

```text
frontend/   React SPA — datasets, pipeline list, node-graph editor, run inspection
backend/    FastAPI app — REST API under /api, SQLite via SQLAlchemy
backend/app/pipeline/   graph schemas + node handlers (pure pandas transforms)
backend/app/workers/    isolated execution workers (subprocesses)
```

The backend validates graphs, persists pipelines/runs, and dispatches executions to sandboxed workers. Run artifacts (CSVs, previews, logs) are written under `backend/data/runs/`; datasets live under `backend/data/datasets/`.

## 6. Repository structure

```text
backend/app/            FastAPI application (api, services, pipeline engine, workers)
backend/tests/          pytest suite (auth, datasets, pipelines, runs)
frontend/src/           React pages, pipeline components, services
frontend/tests/         Vitest + Playwright e2e tests
scripts/                Windows dev helpers
PIPELINELAB-DEVELOPMENT-PLAN.md   architecture + milestone plan
docs/                   Documentation
DEPLOYMENT.md           Deployment guide and environment reference
Dockerfile              Container build
.github/workflows/      CI
```

## 7. Local setup

Requirements: Node.js 20+, Python 3.11+.

```bat
scripts\install-dependencies.bat
```

Or manually:

```powershell
cd backend
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
cd ..\frontend
npm install
```

## 8. Environment variables

See `.env.example`. All optional for local development; prefix is `PIPELINELAB_`:

- `PIPELINELAB_DATABASE_URL` — SQLite URL
- `PIPELINELAB_DATA_DIRECTORY` — datasets/runs/artifacts directory
- `PIPELINELAB_FRONTEND_DIST` — path to built frontend
- `PIPELINELAB_CORS_ORIGINS` — allowed origins
- `PIPELINELAB_BACKEND_HOST` / `PIPELINELAB_BACKEND_PORT` — bind address/port
- `PIPELINELAB_MAX_UPLOAD_SIZE_BYTES`, `PIPELINELAB_MAX_DATASET_ROWS`, `PIPELINELAB_MAX_DATASET_COLUMNS` — input limits
- `PIPELINELAB_RUN_TIMEOUT_SECONDS`, `PIPELINELAB_MAX_PREVIEW_ROWS`, `PIPELINELAB_MAX_ARTIFACT_BYTES` — execution budgets
- `PIPELINELAB_COOKIE_SECURE`, `PIPELINELAB_SESSION_TTL_DAYS` — session hardening

No secrets are required or committed.

## 9. Running the application

```bat
scripts\start-pipelinelab.bat
```

Frontend: http://127.0.0.1:5174 · API docs: http://127.0.0.1:8010/docs

For production builds: `cd frontend && npm run build`, then run uvicorn — the backend serves `frontend/dist`.

## 10. Running tests

```bat
scripts\test-backend.bat     :: pytest suite
scripts\test-frontend.bat    :: lint/typecheck/vitest
scripts\test-e2e.bat         :: Playwright e2e
```

See `docs/TESTING.md` for details.

## 11. Security and data handling

- Cookie-session auth with hashed passwords; HttpOnly + Secure cookies in production
- Strict per-user isolation — pipelines, datasets, and runs are owner-scoped; cross-user access returns 404
- Pipeline graphs are validated schemas; execution happens in isolated worker subprocesses with row/column/memory/artifact budgets and timeouts — arbitrary host commands cannot be injected through node configs
- Uploads restricted by type, size, and row/column caps
- Generic error responses; no internals exposed

## 12. Live demo

https://pipelinelab.scythe3d.hackclub.app — create a free account to build and run pipelines.

## 13. Screenshots

![Datasets](docs/screenshots/datasets.png)
![Dataset detail](docs/screenshots/dataset-detail.png)
![Pipeline list](docs/screenshots/pipelines.png)
![Pipeline editor](docs/screenshots/pipeline-editor.png)

## 14. Known limitations

- In-memory pandas execution bounded by configured budgets — no cloud offload, no datasets larger than the caps
- Single-process API; heavy runs are serialized one-at-a-time by design
- SQLite metadata store — portfolio scale, not warehouse scale
