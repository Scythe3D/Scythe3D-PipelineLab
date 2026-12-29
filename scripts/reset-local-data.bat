@echo off
setlocal EnableExtensions
set "ROOT=%~dp0.."
echo This will stop PipelineLab and delete local runtime data under backend\data.
choice /c YN /n /m "Continue? (Y/N): "
if errorlevel 2 exit /b 0
call "%ROOT%\scripts\stop-pipelinelab.bat"
if exist "%ROOT%\backend\data" rmdir /s /q "%ROOT%\backend\data"
if exist "%ROOT%\data" rmdir /s /q "%ROOT%\data"
echo Local PipelineLab data reset.
endlocal
