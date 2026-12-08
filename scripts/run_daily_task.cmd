@echo off
rem Manual alternative to the scheduled task (which uses scriptsun_daily_task.pyw). Runs from the repository root.
cd /d "%~dp0.."
if not exist logs mkdir logs
".venv\Scripts\python.exe" -m awf.daily --quiet >> "logs\daily_task.log" 2>&1
