@echo off
setlocal EnableExtensions
set "ROOT=%~dp0.."
echo Starting PipelineLab backend and frontend in separate windows...
start "PipelineLab API" cmd /k "%ROOT%\scripts\run-backend.bat"
start "PipelineLab UI" cmd /k "%ROOT%\scripts\run-frontend.bat"
echo Backend:  http://127.0.0.1:8010/docs
echo Frontend: http://127.0.0.1:5174
endlocal
