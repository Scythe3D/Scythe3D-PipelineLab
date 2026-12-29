@echo off
setlocal EnableExtensions
set "ROOT=%~dp0.."
cd /d "%ROOT%\frontend"
set "PATH=C:\Program Files\nodejs;%PATH%"
where npm >nul 2>nul
if errorlevel 1 (
  echo npm was not found.
  exit /b 1
)
if not exist "node_modules" (
  echo node_modules is missing. Run scripts\install-dependencies.bat first.
  exit /b 1
)
call npm run lint
if errorlevel 1 exit /b 1
call npm run typecheck
if errorlevel 1 exit /b 1
call npm test
endlocal
