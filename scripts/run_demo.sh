#!/usr/bin/env bash
set -e

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$DIR"

echo "======================================================================"
echo "🌾 KISAN VOICE AGENT — STARTING LIVE DEMO"
echo "======================================================================"

PYTHON_EXE="python3"
if [ -f "backend/.venv/bin/python" ]; then
    PYTHON_EXE="backend/.venv/bin/python"
elif [ -f "backend/.venv/Scripts/python.exe" ]; then
    PYTHON_EXE="backend/.venv/Scripts/python.exe"
fi

echo "[1/4] Running Environment Readiness Check..."
$PYTHON_EXE scripts/check_env.py
echo ""

echo "[2/4] Starting FastAPI backend on http://0.0.0.0:8000..."
(cd backend && ../$PYTHON_EXE -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload) &
BACKEND_PID=$!

echo "[3/4] Starting Next.js frontend on http://localhost:3000..."
(cd frontend && npm run dev) &
FRONTEND_PID=$!

cleanup() {
    echo "Stopping servers..."
    kill $BACKEND_PID 2>/dev/null || true
    kill $FRONTEND_PID 2>/dev/null || true
    exit 0
}
trap cleanup SIGINT SIGTERM

echo ""
echo "======================================================================"
echo "🚀 DEMO SERVICES LAUNCHED SUCCESSFULLY"
echo "======================================================================"
echo ""
echo "💻 Laptop Presenter Dashboard: http://localhost:3000/dashboard"
echo "📱 Judge Mobile Browser Call:  http://localhost:3000/call"
echo ""
echo "🌐 Free phone tunneling commands:"
echo "   cloudflared tunnel --url http://localhost:3000"
echo "   or: ngrok http 3000"
echo "======================================================================"
echo ""
echo "Press Ctrl+C to stop both servers."

wait
