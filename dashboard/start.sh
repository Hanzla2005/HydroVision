#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"

echo "============================================================"
echo "  FloodLens AI — Intelligent Flood Detection Platform"
echo "============================================================"

# 1. Ensure .env exists (copy example if absent)
if [ ! -f ".env" ] && [ -f ".env.example" ]; then
  cp .env.example .env
  echo "[Setup] Created .env from .env.example"
fi

# 2. Backend virtualenv & dependencies
if [ ! -d "backend/.venv" ]; then
  echo "[Setup] Creating Python virtual environment at backend/.venv..."
  python3 -m venv backend/.venv
fi

if ! backend/.venv/bin/python -c "import fastapi, uvicorn, numpy, scipy, PIL" >/dev/null 2>&1; then
  echo "[Setup] Installing Python backend & ML dependencies..."
  backend/.venv/bin/pip install -r backend/requirements.txt
fi

# 3. Ensure trained model checkpoint & curated samples exist
if [ ! -f "ml/artifacts/floodlens_unet.pt" ] && [ ! -f "ml/artifacts/floodlens_spectral_net.npz" ]; then
  echo "[ML] Training FloodLens model and generating sample GeoTIFFs..."
  if backend/.venv/bin/python -c "import torch" >/dev/null 2>&1; then
    backend/.venv/bin/python ml/train.py
  else
    backend/.venv/bin/python ml/spectral_net.py
  fi
fi

# 4. Frontend dependencies
if [ ! -d "frontend/node_modules" ]; then
  echo "[Setup] Installing React frontend dependencies..."
  npm install --prefix frontend
fi

# 5. Launch Backend & Frontend together with clean shutdown trap
cleanup() {
  echo ""
  echo "[FloodLens AI] Shutting down backend and frontend..."
  [ -n "${BACKEND_PID:-}" ] && kill "$BACKEND_PID" 2>/dev/null || true
  [ -n "${FRONTEND_PID:-}" ] && kill "$FRONTEND_PID" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

echo "[Start] Launching FastAPI backend on http://localhost:8000 ..."
backend/.venv/bin/uvicorn backend.main:app --host 0.0.0.0 --port 8000 &
BACKEND_PID=$!

# Wait briefly for backend readiness
for _ in $(seq 1 25); do
  if curl -sf http://127.0.0.1:8000/api/health >/dev/null 2>&1; then
    break
  fi
  sleep 0.5
done

echo "[Start] Launching Vite frontend on http://localhost:5173 ..."
npm run dev --prefix frontend -- --host &
FRONTEND_PID=$!

echo ""
echo "  Frontend UI : http://localhost:5173"
echo "  Backend API : http://localhost:8000"
echo "  OpenAPI Docs: http://localhost:8000/docs"
echo ""
echo "Press Ctrl+C to stop both services."

wait "$BACKEND_PID" "$FRONTEND_PID"
