@echo off
setlocal enabledelayedexpansion

echo ======================================================================
echo 🌾 KISAN VOICE AGENT — STARTING LIVE DEMO
echo ======================================================================

cd /d "%~dp0\.."

:: 1. Diagnostic Environment Check
if exist "backend\.venv\Scripts\python.exe" (
    set "PYTHON_EXE=backend\.venv\Scripts\python.exe"
) else (
    set "PYTHON_EXE=python"
)

echo [1/4] Running Environment Readiness Check...
"%PYTHON_EXE%" scripts\check_env.py
echo.

:: 2. Launch FastAPI Backend
echo [2/4] Starting FastAPI backend on http://0.0.0.0:8000...
start "Kisan Voice Backend (FastAPI)" cmd /k "cd /d %~dp0\..\backend && call .venv\Scripts\activate.bat && uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload"

:: 3. Launch Next.js Frontend
echo [3/4] Starting Next.js frontend on http://localhost:3000...
start "Kisan Voice Frontend (Next.js)" cmd /k "cd /d %~dp0\..\frontend && npm run dev"

:: 4. Instructions
echo.
echo ======================================================================
echo 🚀 DEMO SERVICES LAUNCHED SUCCESSFULLY
echo ======================================================================
echo.
echo 💻 Laptop Presenter Dashboard:
echo    http://localhost:3000/dashboard
echo.
echo 📱 Judge Mobile Browser Call:
echo    http://localhost:3000/call
echo.
echo 🌐 To expose to the judge's mobile phone over the internet (free):
echo    Option A (Cloudflare): cloudflared tunnel --url http://localhost:3000
echo    Option B (Ngrok):      ngrok http 3000
echo.
echo * Update NEXT_PUBLIC_BACKEND_URL or PUBLIC_BASE_URL if tunneling.
echo ======================================================================
echo.
pause
