@echo off
setlocal EnableExtensions
cd /d "%~dp0..\backend"

set "PYEXE=python"
where python >nul 2>nul
if errorlevel 1 (
  if exist "%LOCALAPPDATA%\Programs\Python\Python313\python.exe" (
    set "PYEXE=%LOCALAPPDATA%\Programs\Python\Python313\python.exe"
  ) else (
    echo Python was not found.
    exit /b 1
  )
)

if not exist ".venv\Scripts\python.exe" (
  "%PYEXE%" -m venv .venv
  if errorlevel 1 exit /b 1
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
)

set "PIPELINELAB_DATABASE_URL=sqlite:///./data/e2e/pipelinelab.db"
set "PIPELINELAB_DATA_DIRECTORY=./data/e2e"
set "PIPELINELAB_BACKEND_PORT=8001"
set "PIPELINELAB_CORS_ORIGINS=http://127.0.0.1:5175,http://localhost:5175"
set "PIPELINELAB_MAX_UPLOAD_SIZE_BYTES=1048576"
set "PIPELINELAB_MAX_DATASET_ROWS=1000"
set "PIPELINELAB_MAX_DATASET_COLUMNS=100"
set "PIPELINELAB_MAX_PREVIEW_ROWS=50"

echo Starting PipelineLab E2E backend on http://127.0.0.1:8001
".venv\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 8001
