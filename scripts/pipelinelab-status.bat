@echo off
setlocal EnableExtensions
echo Checking PipelineLab status...
netstat -ano | findstr /R /C:":8010 .*LISTENING" >nul && echo Backend port 8010: listening || echo Backend port 8010: not listening
netstat -ano | findstr /R /C:":5174 .*LISTENING" >nul && echo Frontend port 5174: listening || echo Frontend port 5174: not listening
powershell -NoProfile -Command "try { $h = Invoke-RestMethod -Uri 'http://127.0.0.1:8010/api/health' -TimeoutSec 3; Write-Output ('API health: ' + $h.status + ' / ' + $h.database) } catch { Write-Output 'API health: unavailable' }"
powershell -NoProfile -Command "try { $r = Invoke-WebRequest -Uri 'http://127.0.0.1:5174' -UseBasicParsing -TimeoutSec 3; Write-Output ('Frontend HTTP: ' + $r.StatusCode) } catch { Write-Output 'Frontend HTTP: unavailable' }"
endlocal
