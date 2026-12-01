#!/usr/bin/env bash
# OmniTourism - start backend (port 8001) + frontend (port 5180) on macOS / Linux.
# Needs: Python 3.10+, Node.js 20+, PostgreSQL with the "omnitourism" database
# (see create-database.sql). Run:  bash start.sh
set -e
ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT/backend"

PY="$ROOT/backend/venv/bin/python"
if [ ! -x "$PY" ] || ! "$PY" -c "import django, rest_framework, psycopg2" 2>/dev/null; then
  echo "[1/5] Creating Python environment (first run, a few minutes)..."
  rm -rf venv
  python3 -m venv venv
  "$PY" -m pip install --upgrade pip >/dev/null
  "$PY" -m pip install -r requirements.txt
fi
echo "[1/5] Python environment OK"

if [ ! -f .env ]; then
  echo "[2/5] Creating backend/.env"
  cat > .env <<ENV
DJANGO_DEBUG=true
DJANGO_SECRET_KEY=local-dev-only-omnitourism-key-change-for-production
POSTGRES_DB=omnitourism
POSTGRES_USER=omnitourism
POSTGRES_PASSWORD=omnitourism
POSTGRES_HOST=localhost
POSTGRES_PORT=5432
ENV
fi

echo "[3/5] Applying database migrations..."
if ! "$PY" manage.py migrate --noinput; then
  echo
  echo "ERROR: cannot reach the 'omnitourism' database. Create it once as the postgres user:"
  echo "  sudo -u postgres psql -c \"CREATE USER omnitourism WITH PASSWORD 'omnitourism' CREATEDB;\""
  echo "  sudo -u postgres psql -c \"CREATE DATABASE omnitourism OWNER omnitourism;\""
  exit 1
fi

if [ ! -f .seeded ]; then
  echo "[4/5] Loading demo data..."
  "$PY" manage.py seed_demo && echo seeded > .seeded
fi

echo "[5/5] Starting servers..."
"$PY" manage.py runserver 8001 &
API_PID=$!
cd "$ROOT/frontend"
[ -d node_modules/vite ] || npm install
trap 'kill $API_PID 2>/dev/null' EXIT
echo
echo "  App:      http://localhost:5180"
echo "  API docs: http://127.0.0.1:8001/api/docs/"
echo "  Logins:   traveler / agent / supplier / admin   Password: Omni@2026!"
echo "  Stop with Ctrl+C"
echo
npm run dev
