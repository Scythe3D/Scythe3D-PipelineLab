# PipelineLab

PipelineLab is a local-first, $0-cost visual data pipeline builder for Windows. It uses React, TypeScript, Vite, FastAPI, pandas, and SQLite, with no paid APIs, subscriptions, hosting, or mandatory accounts.

## Current milestone

Milestone 3 implements execution and release readiness:

- Reproducible runs with exact graph snapshots, semantic graph hashes, engine/app versions, settings, and dataset SHA-256 bindings.
- Isolated Python worker subprocesses for execution; workers never touch SQLite directly.
- Genuine timeout and cancellation with Windows process-tree termination, one-heavy-run-at-a-time coordination, and crash/interrupted-run recovery.
- Staging directories and atomic artifact commits; failed, cancelled, timed-out, or interrupted runs leave no partial artifacts.
- Accurate bounded previews from actual node outputs, node-level metrics/statuses/errors, run history, and detailed execution inspection.
- Functional export nodes producing complete CSV/XLSX artifacts within configured budgets.
- Pipeline editor, accessible node list, validation, CRUD, and dataset import from Milestones 1–2 remain intact.

Execution is bounded in-memory pandas work constrained by configured row/column/memory/artifact budgets; there is no cloud offload.

## Quick start

From the project root in PowerShell or Command Prompt:

```bat
scripts\install-dependencies.bat
scripts\start-pipelinelab.bat
scripts\pipelinelab-health-check.bat
```

Then open:

- Frontend: http://127.0.0.1:5174
- Backend API docs: http://127.0.0.1:8010/docs

Stop the app with:

```bat
scripts\stop-pipelinelab.bat
```

Reset local runtime data with:

```bat
scripts\reset-local-data.bat
```

PipelineLab uses backend port `8010` and frontend port `5174` by default so it can run alongside DataGuard, which uses `8000`/`5173`.

## Testing

```bat
scripts\test-backend.bat
scripts\test-frontend.bat
scripts\test-e2e.bat
```

See `docs/TESTING.md` for details.

## Documentation

- `PIPELINELAB-DEVELOPMENT-PLAN.md` — approved architecture and milestone plan.
- `docs/ARCHITECTURE.md` — system architecture.
- `docs/SETUP.md` — installation and configuration.
- `docs/USAGE.md` — using the dataset workspace.
- `docs/TESTING.md` — backend, frontend, and E2E tests.
- `docs/SECURITY.md` — local security and data-handling notes.
- `docs/LIMITATIONS.md` — current milestone limitations.

## Accounts, security, and deployment

The app requires sign-in: visitors can use the instant demo workspace or create an account. All user data is isolated per account on the server. See [DEPLOYMENT.md](DEPLOYMENT.md) for production deployment, environment variables, backups, and operations.
