@echo off
rem One-click AWF update: fetch the newest data, re-run the forecast, rebuild the
rem dashboard and scoreboard, then open the dashboard. Double-click this file, or run
rem "update" from a terminal in this folder.
setlocal
cd /d "%~dp0"
title AWF update

if not exist ".venv\Scripts\python.exe" (
  echo Could not find the project Python at .venv\Scripts\python.exe
  echo Create the .venv first, then run this again.
  pause
  exit /b 1
)

echo Updating the AWF forecast. This usually takes a few minutes...
echo.
".venv\Scripts\python.exe" -m awf.daily
set CODE=%ERRORLEVEL%
echo.

set STATUS=unknown
for /f "usebackq delims=" %%S in (`.venv\Scripts\python.exe -c "import json; print(json.load(open(r'outputs\daily\health.json', encoding='utf-8')).get('status', 'unknown'))" 2^>nul`) do set STATUS=%%S

if "%CODE%"=="0" (
  echo Done. Forecast, dashboard and scoreboard are up to date.
) else if "%CODE%"=="2" (
  if "%STATUS%"=="stale" (
    echo Done. No newer weather data is available yet, so the last forecast was kept.
  ) else if "%STATUS%"=="degraded" (
    echo Done, but some sources were unavailable. The forecast was still published.
  ) else (
    echo Done with warnings. Status: %STATUS%. See the message above.
  )
) else (
  echo The update failed, so the last good forecast was kept. See the message above.
)

if exist "outputs\daily\dashboard\index.html" start "" "outputs\daily\dashboard\index.html"

if not "%CODE%"=="0" pause
exit /b %CODE%
