@echo off
setlocal EnableExtensions
cd /d "%~dp0..\frontend"
set "PATH=C:\Program Files\nodejs;%PATH%"
set "VITE_PROXY_TARGET=http://127.0.0.1:8001"
where npm >nul 2>nul
if errorlevel 1 (
  echo npm was not found.
  exit /b 1
)
if not exist "node_modules" (
  echo node_modules is missing. Run scripts\install-dependencies.bat first.
  exit /b 1
)
echo Starting PipelineLab E2E frontend on http://127.0.0.1:5175
call npm run dev -- --host 127.0.0.1 --port 5175
