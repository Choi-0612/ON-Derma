# ON.Derma Backend & AI Engine (`on-derma-gemma-ui`)

**ON.Derma (온더마)** 의 FastAPI 백엔드, ChromaDB 한국어 RAG 검색, `Gemma 4 12B (4-bit)` 듀얼 추론 엔진, Antigravity CLI 보완 파이프라인, 올리브영 TOP 100 본품 매칭 및 OAuth 2.0 인증 모듈을 담당합니다.

- **실서버 배포**: **Modal Serverless L4 GPU** (`modal_app.py`, 유휴 5분 후 자동 Scale-to-Zero)
- **연동 프론트엔드**: https://on-derma.vercel.app (`on-derma-next`)

---

## 핵심 아키텍처

1. **듀얼 추론 백엔드 (`ai/local_model.py`)**
   - **클라우드 서버 (Linux / Modal L4 GPU)**: Hugging Face `transformers` + `bitsandbytes` 4-bit (`ClementeH/gemma-4-12B-it-bnb-4bit`)
   - **개발 환경 (macOS Apple Silicon)**: `mlx-lm` 4-bit 자동 분기
2. **전문가 지식 RAG & 보완 (`ai/retrieval.py`, `ai/web_supplement.py`)**
   - AI-Hub 공공 데이터 21,153건 전수 감사·정제 후 `ChromaDB`에 13,107건 색인 (`jhgan/ko-sroberta-multitask`)
   - 4-bit 양자화 출력 제어 토큰 정제(`final_response`) 및 단계·성분 공백 감지 시 Antigravity CLI(`agy`) 보완 병합
3. **결정론적 제품 추천 및 기획세트 오염 차단 (`ai/recommend.py`, `scripts/audit_products.py`)**
   - LLM 환각을 원천 차단하기 위해 상품 추천은 Python 코드로만 SQLite DB를 조회·검증
   - 올리브영 스킨케어 TOP 100 중 타 제형 증정품 전성분이 섞인 기획세트 42건을 분리·제외하고 순수 본품 58건만 매칭
4. **OAuth 2.0 전용 인증 및 볼륨 영속화 (`backend/oauth.py`, `backend/auth.py`, `modal_app.py`)**
   - 보안 정책상 자체 이메일 회원가입·비밀번호 로그인은 `EMAIL_AUTH_ENABLED=false`로 비활성화(`403`)
   - 카카오(`scope=profile_nickname`, `prompt=select_account`) 및 Google OAuth 2.0 전용 로그인, `DELETE /api/auth/me` 회원탈퇴 지원
   - 인증 변경 직후 `storage_vol.commit()` 미들웨어로 SQLite 세션을 Modal Volume에 즉시 영속화

---

## 클라우드 배포 (Modal Serverless L4 GPU)

### 1. Modal 시크릿 및 볼륨 준비
```bash
# 1) OAuth 시크릿 등록 (카카오·Google 키)
modal secret create on-derma-oauth \
  OAUTH_BASE_URL=https://on-derma.vercel.app \
  FRONTEND_BASE_URL=https://on-derma.vercel.app \
  KAKAO_CLIENT_ID=<kakao_rest_api_key> \
  KAKAO_CLIENT_SECRET=<kakao_client_secret> \
  GOOGLE_CLIENT_ID=<google_client_id> \
  GOOGLE_CLIENT_SECRET=<google_client_secret>

# 2) 영속 볼륨에 DB/벡터 인덱스 업로드 및 모델 가중치 사전 캐싱
modal volume put on-derma-storage storage/ /
modal run modal_app.py::prepare_models
```

### 2. 백엔드 배포
```bash
modal deploy modal_app.py
```

---

## 주요 API 엔드포인트

| Method | Endpoint | 설명 |
| :---: | :--- | :--- |
| `GET` | `/api/health` | AI 엔진 준비 상태, 색인 지식 수 및 추천 가능 본품 수 조회 |
| `GET` | `/api/auth/providers` | 활성화된 OAuth 제공자(카카오·Google) 목록 조회 |
| `POST` | `/api/auth/oauth/{provider}/start` | OAuth 2.0 인가 URL 생성 및 브라우저 바인딩 쿠키 발급 |
| `GET` | `/api/auth/oauth/{provider}/callback` | OAuth 콜백 처리, 세션 발급 및 메인페이지(`/`) 리다이렉트 |
| `GET` / `DELETE` | `/api/auth/me` | 현재 로그인 계정 조회 / 회원탈퇴(계정·상담 기록 일괄 삭제) |
| `POST` | `/api/sessions` | 게스트·회원 상담 세션 생성 |
| `POST` | `/api/sessions/{id}/analyses` | 맞춤형 4단계 메이크업 가이드 및 추천 성분 비동기 생성 |
| `POST` | `/api/sessions/{id}/products` | 제형·예산·기피성분 조건 기반 올리브영 본품 즉시 재조회 |
| `GET` / `POST` | `/api/skin-type/questionnaire` · `assess` | 바우만 4축(BSTI 16유형) 문항 조회 및 진단 |

---

## 테스트 및 데이터 관리

```bash
# 단위·통합 회귀 테스트 실행
pytest -q

# 데이터 전처리 및 벡터 인덱스 재구축
python -m scripts.data
python -m scripts.build_index --rebuild
```

> 과거 개발·실험·검수 상세 기록은 `docs/` 폴더에 아카이브되어 있습니다.
