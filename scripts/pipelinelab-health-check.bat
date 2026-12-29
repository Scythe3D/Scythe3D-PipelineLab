@echo off
setlocal EnableExtensions
echo Waiting for PipelineLab backend and frontend health...
powershell -NoProfile -Command "$ok=$false; for($i=0;$i -lt 30;$i++){ try { $h=Invoke-RestMethod -Uri 'http://127.0.0.1:8010/api/health' -TimeoutSec 2; $f=Invoke-WebRequest -Uri 'http://127.0.0.1:5174' -UseBasicParsing -TimeoutSec 2; if($h.status -eq 'ok' -and $f.StatusCode -eq 200){$ok=$true; break} } catch {}; Start-Sleep -Seconds 1 }; if($ok){ Write-Output 'PipelineLab is healthy.'; exit 0 } else { Write-Output 'PipelineLab did not become healthy.'; exit 1 }"
if errorlevel 1 exit /b 1
echo PipelineLab is healthy.
endlocal
