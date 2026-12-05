@echo off
cd /d %~dp0
start "" http://127.0.0.1:8000
D:\Python312\python.exe -m uvicorn panel.app:app --host 127.0.0.1 --port 8000 --reload
pause
