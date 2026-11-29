@echo off
cd /d "%~dp0"
set LOG=docker_check.log
echo === docker compose check %DATE% %TIME% === > %LOG%
docker --version >> %LOG% 2>&1 || (echo Docker is not installed or Docker Desktop is not running. Start Docker Desktop and run this again. & pause & exit /b 1)
if not exist .env (echo .env is missing: copy .env.example to .env and put your key in it. & pause & exit /b 1)
echo Building and starting (first time takes several minutes)...
docker compose up -d --build >> %LOG% 2>&1
if errorlevel 1 (echo docker compose up FAILED. See %LOG%. & pause & exit /b 1)
echo Waiting for the API (up to 3 minutes)...
powershell -NoProfile -Command "$ok=$false; 1..36 | % { try { $r=Invoke-WebRequest -UseBasicParsing http://localhost:8000/healthz -TimeoutSec 5; if($r.StatusCode -eq 200){$ok=$true; $r.Content; break} } catch { Start-Sleep 5 } }; if(-not $ok){ 'API NOT HEALTHY' ; exit 1 }" >> %LOG% 2>&1
set API=%ERRORLEVEL%
powershell -NoProfile -Command "foreach($u in 'http://localhost:9090/-/ready','http://localhost:3000/api/health'){ try{ $r=Invoke-WebRequest -UseBasicParsing $u -TimeoutSec 10; \"$u -> $($r.StatusCode)\" }catch{ \"$u -> FAILED\" } }" >> %LOG% 2>&1
docker compose ps >> %LOG% 2>&1
type %LOG%
echo.
if "%API%"=="0" (echo RESULT: API healthy. Open http://localhost:8000 , Prometheus 9090 , Grafana 3000.) else (echo RESULT: API did not become healthy. See %LOG%.)
echo When done testing, stop everything with:  docker compose down
pause
