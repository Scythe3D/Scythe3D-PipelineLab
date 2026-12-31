# PipelineLab — Deployment & Operations

## Architecture

Single-container application: the FastAPI backend serves both `/api/*` and the
built React SPA (when `PIPELINELAB_FRONTEND_DIST` points at a directory
containing `index.html`). Persistent state lives under one data directory:

- `pipelinelab.db` — users, sessions, datasets, pipelines, runs (SQLite via `PIPELINELAB_DATABASE_URL`)
- `data/` — uploaded CSV/XLSX payloads and pipeline run artifacts

Pipeline execution runs in-process with per-run timeouts
(`PIPELINELAB_RUN_TIMEOUT_SECONDS`), row/byte caps on artifacts
(`PIPELINELAB_MAX_ARTIFACT_BYTES`), and interrupted-run recovery on startup.
Node operations are dataframe transformations only — no arbitrary code
execution or shell access is exposed.

## Prerequisites

- Python 3.12+, Node.js 22+ (local development)
- Docker + Docker Compose, **or** a Fly.io account (`flyctl`)

## Local development

```bash
# Backend (port 8010)
cd backend
python -m venv .venv && .venv\Scripts\activate
pip install -r requirements-dev.txt
uvicorn app.main:app --reload --port 8010

# Frontend (port 5174, proxies /api -> 127.0.0.1:8010)
cd frontend
npm ci
npm run dev
```

## Environment variables

See `.env.example`. Key production settings:

| Variable | Purpose |
|---|---|
| `PIPELINELAB_DATABASE_URL` | SQLite URL for metadata |
| `PIPELINELAB_DATA_DIRECTORY` | Upload/artifact storage root |
| `PIPELINELAB_FRONTEND_DIST` | Built SPA directory served at `/` |
| `PIPELINELAB_COOKIE_SECURE` | `true` behind HTTPS |
| `PIPELINELAB_CORS_ORIGINS` | Comma-separated extra origins; empty = same-origin only |
| `PIPELINELAB_RUN_TIMEOUT_SECONDS` | Per-run execution timeout (default 300) |
| `PIPELINELAB_MAX_UPLOAD_SIZE_BYTES` / `PIPELINELAB_MAX_DATASET_ROWS` | Upload limits |
| `PIPELINELAB_MAX_DATASETS_PER_USER` / `PIPELINELAB_MAX_USER_STORAGE_BYTES` / `PIPELINELAB_MAX_TOTAL_STORAGE_BYTES` | Storage quotas (0 disables) |
| `PIPELINELAB_MAX_RUNS_PER_USER` / `PIPELINELAB_MAX_QUEUED_RUNS` | Run history cap and queue depth |
| `PIPELINELAB_RUN_RETENTION_DAYS` / `PIPELINELAB_TMP_MAX_AGE_HOURS` | Retention windows |
| `PIPELINELAB_UPLOAD_RATE_LIMIT_PER_HOUR` / `PIPELINELAB_RUN_RATE_LIMIT_PER_HOUR` / `PIPELINELAB_AUTH_RATE_LIMIT` | Rate limits (0 disables) |

Maintenance: `python -m app.maintenance --cleanup [--dry-run] [--json]` from `backend/` runs the same idempotent retention job used in tests — schedule it with a systemd timer or cron.

No API keys or third-party secrets are required.

## Docker

```bash
docker build -t pipelinelab .
docker run -p 8000:8000 -v pipelinelab-data:/data \
  -e PIPELINELAB_DATA_DIRECTORY=/data \
  -e PIPELINELAB_DATABASE_URL=sqlite:////data/pipelinelab.db \
  -e PIPELINELAB_FRONTEND_DIST=/app/frontend_dist \
  -e PIPELINELAB_COOKIE_SECURE=true \
  pipelinelab
```

Or `docker compose up -d --build`.

## Fly.io deployment

```bash
flyctl auth login
flyctl apps create scythe3d-pipelinelab   # once
flyctl volumes create pipelinelab_data --size 1 -r ord   # once
flyctl deploy --remote-only
```

Health check: `https://<app>.fly.dev/api/health`

## Backups

```bash
flyctl ssh console -a scythe3d-pipelinelab
cd /data && tar czf - pipelinelab.db data > /tmp/pipelinelab-backup.tgz
flyctl ssh sftp get /tmp/pipelinelab-backup.tgz ./pipelinelab-backup.tgz -a scythe3d-pipelinelab
```

## Logs & rollback

```bash
flyctl logs -a scythe3d-pipelinelab
flyctl releases -a scythe3d-pipelinelab
flyctl deploy --image <previous-image> -a scythe3d-pipelinelab
```

## Security notes

- Passwords are PBKDF2-SHA256 hashed; sessions are random tokens stored hashed.
- Cookies are `HttpOnly`, `SameSite=Lax`, `Secure` in production.
- Auth endpoints are rate-limited; all dataset/pipeline/run routes verify
  ownership server-side.
- Uploads are extension- and content-validated, size-capped, and stored outside
  the web root with traversal guards.
- Pipeline graphs are validated as DAGs before execution; runs are bounded by
  timeouts, row caps, and artifact size limits.
- Remaining risk: pipeline execution shares the API process — acceptable for a
  portfolio workload; move execution to an isolated worker if exposed publicly
  at scale.

## Production hosting (serv00)

This app is served in production from a shared serv00.com account (free tier, no payment method) at `https://<login>.serv00.net/pipelinelab/`. All three Scythe3D apps run inside one gateway process that mounts this backend under `/pipelinelab`; see the `serv00-gateway` bundle README for the full setup, updates, and backup procedure. Persistent data lives under `~/scythe3d/data/` on the serv00 account.

The Docker/Fly.io instructions above remain valid alternative deployment paths.
