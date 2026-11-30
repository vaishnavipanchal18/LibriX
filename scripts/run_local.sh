#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

if [ ! -d ".venv" ]; then
  echo "Creating virtual environment..."
  python3 -m venv .venv
  .venv/bin/pip install -r backend/requirements.txt
fi

export DATABASE_URL="${DATABASE_URL:-sqlite:///./librix_local.db}"
export DEPLOYMENT_MODE="${DEPLOYMENT_MODE:-local}"
export SERVE_FRONTEND="true"
export CORS_ORIGINS="http://localhost:8000,http://127.0.0.1:8000,http://localhost:8080,http://localhost"

echo "============================================================"
echo " Starting LibriX Full-Stack Server on http://localhost:8000"
echo " Swagger API Docs: http://localhost:8000/docs"
echo " Demo Accounts:"
echo "   Student:   student@librix.local   / ChangeMe!LibriXStu2026"
echo "   Librarian: librarian@librix.local / ChangeMe!LibriXLib2026"
echo "   Admin:     admin@librix.local     / ChangeMe!LibriX2026"
echo "============================================================"

exec .venv/bin/uvicorn backend.app.main:app --host 0.0.0.0 --port 8000 --reload
