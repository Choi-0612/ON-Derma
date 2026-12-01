# ON.Derma — 로컬 AI 기반 맞춤형 메이크업·스킨케어 성분 가이드

Next.js(`on-derma-next`) 프론트엔드와 FastAPI + 온디바이스 `Gemma 4 12B (4-bit MLX)` + 로컬 CLI 보완 파이프라인(`on-derma-gemma-ui`)으로 구성된 서비스입니다.

## 디렉터리 구조
- `on-derma-next/` — Next.js App Router 기반 웹 UI (1분 문진, BSTI 16유형 진단·해설, 3탭 가이드, 제품 비교)
- `on-derma-gemma-ui/` — FastAPI 백엔드, RAG 검색(ChromaDB + SQLite), `Gemma 4 12B` 로컬 추론, CLI 보완 파이프라인
- `oliveyoung_skincare_top100/` — 올리브영 스킨케어 TOP 100 수집 카탈로그 데이터

## 대용량 에셋 배치 (실행 전 필수)
GitHub 파일 용량 제한(100 MB) 때문에 모델과 벡터 DB는 별도 배포합니다.

1. **로컬 LLM 모델 (`mlx-community/gemma-4-12B-it-4bit`, 약 6.3 GB)**
   ```bash
   pip install -U huggingface_hub
   huggingface-cli download mlx-community/gemma-4-12B-it-4bit \
     --local-dir on-derma-gemma-ui/models/gemma-4-12B-it-4bit
   ```
2. **DB 및 벡터 인덱스 (`on-derma-gemma-ui/storage/`)**
   - GitHub Releases에서 배포된 `storage.zip`을 `on-derma-gemma-ui/storage/`에 압축 해제하거나,
   - 아래 명령어로 `data/processed-details-2026-10-18/knowledge.jsonl`에서 직접 재구축합니다:
     ```bash
     cd on-derma-gemma-ui
     .venv/bin/python -m scripts.build_index --rebuild
     ```

## 로컬 실행 방법
```bash
# 1. 백엔드 환경 설정
cd on-derma-gemma-ui
cp .env.example .env   # AI_ENABLED=true 설정
bash scripts/setup.sh

# 2. 프론트엔드 설치 및 통합 실행 (Frontend :3000 + Backend :8010)
cd ../on-derma-next
npm install
npm run start:local
```
