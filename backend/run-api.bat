@echo off
cd /d "%~dp0"
set PYTHONPATH=%CD%
echo.
echo   API docs:  http://127.0.0.1:8000/docs
echo   Health:    http://127.0.0.1:8000/health
echo.
if not exist ".venv\Scripts\uvicorn.exe" (
  echo Missing venv. Run: python -m venv .venv ^&^& .venv\Scripts\pip install -r requirements.txt
  exit /b 1
)
".venv\Scripts\uvicorn.exe" app.main:app --reload --host 127.0.0.1 --port 8000
