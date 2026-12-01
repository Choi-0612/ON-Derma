#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
if command -v uv >/dev/null 2>&1; then
  task_uv="$(command -v uv)"
else
  if [ ! -x .bootstrap/bin/uv ]; then
    python3 -m pip install --target .bootstrap uv
  fi
  task_uv="$PWD/.bootstrap/bin/uv"
fi
"$task_uv" sync --python 3.11 --extra ai --locked
.venv/bin/playwright install chromium
[ -d frontend ] && (cd frontend && npm ci && npm run build) || true
echo "설치 완료. README의 데이터 준비 → 인덱스 구축 → AI 활성화 순서로 진행하세요."

