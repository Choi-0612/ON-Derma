#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
frontend_dir="$PWD"
backend_dir="$(cd ../on-derma-gemma-ui && pwd)"

if [ ! -x "$backend_dir/.venv/bin/uvicorn" ]; then
  echo "on-derma-gemma-ui에서 scripts/setup.sh를 먼저 실행하세요."
  exit 1
fi

if python3 -c "import socket; exit(0 if any(socket.socket().connect_ex(('127.0.0.1', p)) == 0 for p in (3000, 8010)) else 1)" 2>/dev/null; then
  echo "기존 실행 중인 로컬 서버(3000/8010 포트)를 재시작을 위해 종료합니다..."
  existing_pids="$(lsof -ti tcp:3000,8010 2>/dev/null || true)"
  [ -z "$existing_pids" ] || kill $existing_pids 2>/dev/null || true
  pkill -f "next-server" 2>/dev/null || true
  pkill -f "next/dist/bin/next start" 2>/dev/null || true
  pkill -f "backend.main:app" 2>/dev/null || true
  for _ in 1 2 3 4 5 6; do
    sleep 0.5
    python3 -c "import socket; exit(0 if any(socket.socket().connect_ex(('127.0.0.1', p)) == 0 for p in (3000, 8010)) else 1)" 2>/dev/null || break
  done
fi

python3 - <<'PY'
import socket
for port in (3000, 8010):
    with socket.socket() as connection:
        if connection.connect_ex(('127.0.0.1', port)) == 0:
            raise SystemExit(f'{port} 포트가 사용 중입니다. 기존 서버를 종료한 뒤 다시 실행하세요.')
PY

export API_ORIGIN=http://127.0.0.1:8010
if [ ! -x node_modules/.bin/next ]; then
  npm ci --no-audit --no-fund
fi
# 소스와 API 설정이 반영된 프로덕션 빌드를 사용합니다.
npm run build

backend_pid=''
frontend_pid=''
cleanup() {
  trap - EXIT INT TERM
  [ -z "$frontend_pid" ] || kill "$frontend_pid" 2>/dev/null || true
  [ -z "$backend_pid" ] || kill "$backend_pid" 2>/dev/null || true
  wait 2>/dev/null || true
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

(
  cd "$backend_dir"
  export FRONTEND_BASE_URL=http://127.0.0.1:3000
  exec .venv/bin/uvicorn backend.main:app --host 127.0.0.1 --port 8010 --workers 1
) &
backend_pid=$!
(
  cd "$frontend_dir"
  exec node node_modules/next/dist/bin/next start --hostname 127.0.0.1 --port 3000
) &
frontend_pid=$!

echo "새 프론트: http://127.0.0.1:3000"
echo "Gemma 준비 상태: http://127.0.0.1:3000/api/health (ai가 ready이면 생성 가능)"
echo "Ctrl+C로 프론트와 백엔드를 함께 종료합니다."
wait "$frontend_pid"
