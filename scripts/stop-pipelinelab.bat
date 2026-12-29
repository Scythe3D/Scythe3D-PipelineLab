@echo off
setlocal EnableExtensions
echo Stopping PipelineLab listeners on ports 8010 and 5174...
for /f "tokens=5" %%a in ('netstat -ano ^| findstr /R /C:":8010 .*LISTENING"') do taskkill /PID %%a /F >nul 2>nul
for /f "tokens=5" %%a in ('netstat -ano ^| findstr /R /C:":5174 .*LISTENING"') do taskkill /PID %%a /F >nul 2>nul
echo Done.
endlocal
