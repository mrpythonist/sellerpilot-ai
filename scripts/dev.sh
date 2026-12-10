#!/bin/sh
# Start the SellerPilot AI development environment without Docker.
# Requires PostgreSQL 16 and Redis running locally, and a .env file in
# apps/api copied from .env.example with real local values.
set -e
cd "$(dirname "$0")/.."
cd apps/api
if [ ! -d .venv ]; then
  python3 -m venv .venv
fi
.venv/bin/pip install -q -r requirements-dev.txt
.venv/bin/alembic upgrade head
.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000 &
API_PID=$!
cd ../web
if [ ! -d node_modules ]; then
  npm install
fi
npm run dev &
WEB_PID=$!
trap 'kill $API_PID $WEB_PID' INT TERM
wait
