@echo off
rem Daily AWF adaptive update, used by scripts\schedule_daily.py. Runs from the repository root.
cd /d "%~dp0.."
if not exist logs mkdir logs
".venv\Scripts\python.exe" -m awf.daily --quiet >> "logs\daily_task.log" 2>&1
