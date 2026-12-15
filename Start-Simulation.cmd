@echo off
setlocal
cd /d "%~dp0"
echo Starting offline simulation. Open http://127.0.0.1:8765/ in your browser.
echo Close any running StreetTwin live session first. All sensor values in this mode are simulated.
py -3 twin.py --simulate
if errorlevel 1 pause
