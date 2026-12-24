@echo off
cd /d "%~dp0"
echo Starting Defect Atlas at http://127.0.0.1:8765/
echo Leave this window open while inspecting photos. Press Ctrl+C to stop.
".venv\Scripts\python.exe" start_live.py
if errorlevel 1 pause
