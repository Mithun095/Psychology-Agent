#!/bin/bash
# Psychology Agent — native startup (single merged service: backend + brain).
#
# Requires MongoDB on :27017. If you don't have it locally, run just Mongo via
# Docker:   docker compose up -d mongo
#
# First run is slow: it creates one venv and installs backend + brain deps
# (langchain/langgraph/torch/sentence-transformers, etc.).

set -e
ROOT="$(cd "$(dirname "$0")" && pwd)"
VENV="$ROOT/.venv"

echo "🚀 Starting Psychology Agent (merged backend + frontend)"

# 1) One Python venv with BOTH backend and agent (brain) dependencies.
if [ ! -d "$VENV" ]; then
  echo "📦 Creating venv + installing deps (first run only, this takes a while)..."
  python3 -m venv "$VENV"
  "$VENV/bin/pip" install -q --upgrade pip
  "$VENV/bin/pip" install -q -r "$ROOT/backend/requirements.txt" -r "$ROOT/agent/requirements.txt"
fi

# 2) Backend (FastAPI + in-process multi-agent brain) on :8000
echo "🔌 [1/2] Backend  -> http://localhost:8000"
( cd "$ROOT/backend" && "$VENV/bin/python" -m uvicorn app.main:app \
    --host 0.0.0.0 --port 8000 --reload > "$ROOT/backend/backend.log" 2>&1 ) &

# 3) Frontend (Next.js) on :3000
echo "💻 [2/2] Frontend -> http://localhost:3000"
if [ ! -d "$ROOT/frontend/node_modules" ]; then
  echo "    Installing frontend deps..."
  ( cd "$ROOT/frontend" && npm install > /dev/null 2>&1 )
fi
( cd "$ROOT/frontend" && npm run dev > "$ROOT/frontend/frontend.log" 2>&1 ) &

sleep 4
echo "------------------------------------------------"
echo "✅ Launched. Give them a few seconds to warm up."
echo "   Frontend: http://localhost:3000"
echo "   Backend:  http://localhost:8000  (docs at /docs)"
echo "   Logs:     backend/backend.log , frontend/frontend.log"
echo "   Note: ensure MongoDB is running on :27017 (docker compose up -d mongo)"
