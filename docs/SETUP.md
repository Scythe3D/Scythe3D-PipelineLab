# Setup

## Requirements

- Windows 10/11.
- Python 3.11+ available as `python` or in the local install location used by the scripts.
- Node.js with npm available, or installed under `C:\Program Files\nodejs`.

## Install

Run:

```bat
scripts\install-dependencies.bat
```

This creates `backend\.venv`, installs Python dependencies, and runs `npm install` in `frontend`.

## Configuration

Copy `.env.example` to `backend\.env` or set environment variables with the `PIPELINELAB_` prefix. Important settings include:

- `PIPELINELAB_BACKEND_PORT` — default `8010`.
- `PIPELINELAB_DATABASE_URL` — default `sqlite:///./pipelinelab.db`.
- `PIPELINELAB_DATA_DIRECTORY` — default `./data` relative to `backend`.
- `PIPELINELAB_MAX_UPLOAD_SIZE_BYTES` — default 50 MiB.
- `PIPELINELAB_MAX_DATASET_ROWS` — default 100,000.
- `PIPELINELAB_MAX_DATASET_COLUMNS` — default 500.
- `PIPELINELAB_MAX_PREVIEW_ROWS` — default 100.
- `PIPELINELAB_CORS_ORIGINS` — comma-separated frontend origins (default `http://127.0.0.1:5174,http://localhost:5174`).

No secrets or accounts are required.
