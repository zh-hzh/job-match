@echo off
chcp 65001 >nul
cd /d %~dp0
set "PY=%~dp0.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=python"

echo Starting MySQL in WSL...
powershell -NoProfile -WindowStyle Hidden -Command "Start-Process wsl.exe -ArgumentList '-d','Ubuntu','-u','root','-e','bash','-lc','systemctl start mysql; exec sleep infinity' -WindowStyle Hidden"
timeout /t 4 /nobreak >nul

echo Starting panel: http://127.0.0.1:8000
echo Keep this window open. Closing it stops the panel.
start "" /b "%PY%" -c "import time,webbrowser; time.sleep(3); webbrowser.open('http://127.0.0.1:8000')"
"%PY%" -m uvicorn panel.app:app --host 127.0.0.1 --port 8000
pause
