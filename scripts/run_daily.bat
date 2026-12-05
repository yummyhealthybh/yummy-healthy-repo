@echo off
REM Yummy Healthyi - daily monitor. Double-click, or let Windows Task Scheduler run it every morning.
cd /d "%~dp0.."
if not exist data\daily mkdir data\daily
python scripts\daily_check.py > data\daily\last-run.log 2>&1
