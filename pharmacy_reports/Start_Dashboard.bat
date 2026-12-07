@echo off
cd /d "%~dp0"
echo Starting Apex Pharmacy Dashboard on http://127.0.0.1:8000 ...
python run_server.py --open
pause
