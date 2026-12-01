#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
if command -v cloudflared >/dev/null 2>&1; then
  exec cloudflared tunnel --url http://127.0.0.1:8010
elif [ -x .bootstrap/cloudflared ]; then
  exec .bootstrap/cloudflared tunnel --url http://127.0.0.1:8010
else
  echo "Cloudflare 공식 cloudflared를 설치하고 다시 실행하세요: https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/downloads/"
  exit 1
fi

