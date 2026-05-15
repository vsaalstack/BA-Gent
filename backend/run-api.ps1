# BA OS — start FastAPI (Swagger at http://127.0.0.1:8000/docs )
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$env:PYTHONPATH = $PSScriptRoot

Write-Host ""
Write-Host "  API docs:  http://127.0.0.1:8000/docs" -ForegroundColor Green
Write-Host "  Health:    http://127.0.0.1:8000/health" -ForegroundColor Green
Write-Host "  (Frontend: cd ..\frontend && npm run dev → http://127.0.0.1:3001 )" -ForegroundColor DarkGray
Write-Host ""

if (-not (Test-Path ".\.venv\Scripts\uvicorn.exe")) {
    Write-Host "Missing venv. Run: python -m venv .venv && .\.venv\Scripts\pip install -r requirements.txt" -ForegroundColor Red
    exit 1
}

& .\.venv\Scripts\uvicorn.exe app.main:app --reload --host 127.0.0.1 --port 8000
