@echo off
cd /d "%~dp0"
where ffmpeg >nul 2>nul || (echo ffmpeg fehlt. Bitte einmalig installieren:  winget install Gyan.FFmpeg & pause & exit /b 1)
if not exist .venv (
  echo Richte das Studio einmalig ein ...
  py -3 -m venv .venv || python -m venv .venv
  .venv\Scripts\python -m pip install -q -r requirements.txt
)
.venv\Scripts\python app.py
pause
