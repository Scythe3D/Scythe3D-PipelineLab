# Testing

## Backend

```bat
scripts\test-backend.bat
```

Runs pytest from `backend` using `backend\.venv`. Tests cover health, CSV/XLSX import, validation limits, worksheet selection, bounded previews, deletion, deterministic column normalization, pipeline graph validation, node-handler semantics, join safety, pipeline CRUD/validation APIs, run success/failure, export integrity, reproducibility, dataset fingerprint blocking, timeout, cancellation, and interrupted-run recovery.

## Frontend unit/lint/type checks

```bat
scripts\test-frontend.bat
```

Runs ESLint, TypeScript type checking, and Vitest.

## End-to-end

```bat
scripts\test-e2e.bat
```

Runs Playwright with Edge. The config starts an isolated backend on port `8001` using `backend\data\e2e` and a Vite dev server on port `5175` proxying `/api` to `8001`, then exercises the landing page, CSV import flow, and the accessible pipeline-editor node-list workflow.

Before running E2E, ensure ports 8001 and 5175 are free or stop any previous E2E servers.
