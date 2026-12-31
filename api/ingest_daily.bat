@echo off
setlocal
cd /d "%~dp0"
set "FAILED="

echo [%date% %time%] Starting daily ingest >> logs\ingest_daily.log

call :step livetennis "--days-back 1 --days-ahead 1"
call :step prizepicks
call :step odds_api
rem Runs here, not in GitHub Actions: TennisAbstract's Cloudflare returns 403 to runner IPs.
call :step elo "--web"
call :step player_stats "--today-only --match-days-back 0 --match-days-ahead 1 --skip-computed-today"

if defined FAILED (
  echo [%date% %time%] Done with FAILED steps:%FAILED% >> logs\ingest_daily.log
  exit /b 1
)
echo [%date% %time%] Done >> logs\ingest_daily.log
exit /b 0

:step
echo [%date% %time%] STEP START %~1 >> logs\ingest_daily.log
.venv\Scripts\python -m app.ingest.%~1 %~2 >> logs\ingest_daily.log 2>&1
set "CODE=%errorlevel%"
if not "%CODE%"=="0" (
  set "FAILED=%FAILED% %~1"
  echo [%date% %time%] STEP FAILED %~1 exit %CODE% >> logs\ingest_daily.log
)
echo [%date% %time%] STEP END %~1 >> logs\ingest_daily.log
exit /b 0
