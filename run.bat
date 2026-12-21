@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe python -m venv .venv || goto :end
.venv\Scripts\python.exe -m pip install -q -r requirements.txt || goto :end
if not exist .env (
  copy .env.example .env >nul
  echo Fill in .env, save it, then run this file again.
  notepad .env
  goto :end
)
.venv\Scripts\python.exe bot.py
:end
pause
