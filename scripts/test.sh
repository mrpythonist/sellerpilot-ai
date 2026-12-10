#!/bin/sh
# Run the SellerPilot AI test suite.
# Backend tests use a fresh SQLite file database. The Alembic migration
# is tested against SQLite in the suite and against a live PostgreSQL
# database separately, when one is available.
set -e
cd "$(dirname "$0")/.."
cd apps/api
if [ ! -d .venv ]; then
  python3 -m venv .venv
  .venv/bin/pip install -q -r requirements-dev.txt
fi
rm -f test.db .dev-outbox.jsonl
DATABASE_URL="sqlite:///./test.db" REDIS_URL="" SECRET_KEY="test-secret-key-for-tests-only" .venv/bin/python -m pytest tests/ -q
rm -f test.db .dev-outbox.jsonl
cd ../web
npm run typecheck
npm run lint
