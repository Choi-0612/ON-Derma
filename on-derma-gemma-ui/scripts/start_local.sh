#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
if [ ! -x .venv/bin/uvicorn ]; then
  echo "먼저 scripts/setup.sh를 실행하세요."
  exit 1
fi
if [ ! -f frontend/dist/index.html ]; then
  (cd frontend && npm ci && npm run build)
fi
exec .venv/bin/uvicorn backend.main:app --host 127.0.0.1 --port 8010 --workers 1

