#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

if [ ! -d ".venv" ]; then
  echo "Creating virtual environment..."
  python3 -m venv .venv
  .venv/bin/pip install -r backend/requirements.txt
fi

PORT="${PORT:-8000}"
while lsof -iTCP:"$PORT" -sTCP:LISTEN -t >/dev/null 2>&1; do
  echo "Port $PORT is already in use; trying next port..."
  PORT=$((PORT + 1))
done

export DATABASE_URL="${DATABASE_URL:-sqlite:///./librix_local.db}"
export DEPLOYMENT_MODE="${DEPLOYMENT_MODE:-local}"
export SERVE_FRONTEND="true"
export CORS_ORIGINS="http://localhost:${PORT},http://127.0.0.1:${PORT},http://localhost:8080,http://localhost"

echo "============================================================"
echo " Starting LibriX Full-Stack Server on http://localhost:${PORT}"
echo " Swagger API Docs: http://localhost:${PORT}/docs"
echo " Demo Accounts:"
echo "   Student:   student@librix.local   / ChangeMe!LibriXStu2026"
echo "   Librarian: librarian@librix.local / ChangeMe!LibriXLib2026"
echo "   Admin:     admin@librix.local     / ChangeMe!LibriX2026"
echo "============================================================"

exec .venv/bin/uvicorn backend.app.main:app --host 0.0.0.0 --port "$PORT"
