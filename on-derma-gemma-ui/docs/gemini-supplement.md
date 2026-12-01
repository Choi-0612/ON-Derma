# Gemini 검색 보완 연결

실행 경로: `on-derma-next` → `/api` → `on-derma-gemma-ui` → 로컬 DB/Gemma → 근거 공백이 있으면 Gemini + Google Search.

## 설정과 실행

백엔드 `.env`에서 `GEMINI_ENABLED=true`, `GEMINI_API_KEY`, `GEMINI_MODEL=gemini-3.8-flash`를 설정한다. 키는 Git 제외 파일에만 저장하며 프론트 환경 변수에 넣지 않는다. 변경 후 `on-derma-next`에서 `npm run start:local`로 재시작한다.

## 언제 검색하는가

선정된 성분의 실제 출처를 기준으로 판단한다. 성분 후보가 없거나, 선택 고민의 출처가 연결되지 않았거나, 번들거림·건조·따가움에 해당하는 성분 역할이 없으면 보완한다. 보습 성분이 있다고 피지 관리 근거까지 충족한 것으로 보지 않는다. 이는 제한적인 규칙이며 모든 화장 불편함의 의미를 판정하는 분류기는 아니다.

검색에는 선택 고민, 피부 타입, 제외 성분, 부족한 근거 유형과 기존 성분명만 보낸다. 사용자 식별자, 세션 ID, 자유 입력 답변 원문은 보내지 않는다. 한 분석당 최대 한 번 요청하며 45초 읽기 제한을 사용한다.

## 응답 계약

분석 결과의 `external_supplement`에 `status`, `gaps`, `findings`, `unanswered`, `search_suggestions`, `provider`, `model`을 저장한다.

각 finding은 `topic`, `ingredient`, `summary`, `evidence_kind`, `study_population`, `studied_formulation`, `limitations`, `sources`, `review_status=pending_review`를 포함한다. JSON Schema로 파싱한 후, 모델이 쓴 URL이 API의 실제 `url_citation` 메타데이터에도 있는지 대조한다. 출처 없는 항목과 제외 성분 후보는 표시하지 않는다. 출처 연결은 원문 내용·효과의 검토가 완료됐다는 뜻이 아니다.

프론트의 바르는 순서·추천 성분 탭에서 별도 수집 카드로 표시하고 다운로드에도 포함한다. Google의 검색 제안 HTML은 스크립트 실행과 동일 출처 접근을 허용하지 않는 sandbox iframe에 표시한다. 자료를 검증된 Knowledge DB나 제품 추천 후보에 자동 편입하지 않는다. 검색 자료는 해당 상담 결과에 보관되며 상담 만료 정책을 따른다. 후속 질문은 기존 로컬 가이드와 근거를 사용한다.

## 실패와 캐시

429는 `quota_exceeded`, 타임아웃·HTTP 오류·잘못된 JSON은 `unavailable`, 인용 근거 부족은 `insufficient`로 반환하고 로컬 결과를 유지한다. 기존 버전의 분석 캐시와 외부 호출에 실패한 분석 캐시는 재생성 시 재사용하지 않는다. 제품 제형·예산 변경은 기존 보완 결과를 보존하며 재검색하지 않는다.

## 2026-11-15 실제 연결 확인

키로 모델 목록 조회 HTTP 200을 확인했다. Interactions API의 실제 검색·구조화 요청은 HTTP 429 할당량 초과로 거절됐다. 따라서 성공 응답 파싱은 테스트 응답으로 검증했으며, 실제 검색 답변 생성 성공은 미확인이다. 프로젝트 할당량·사용량은 https://ai.dev/rate-limit 에서 확인한다. 키의 프로젝트와 생성 요청 할당량을 점검한 뒤 다시 분석하면 재시도한다.

이후 사용자가 제공한 새 키로 백엔드 설정을 교체했다. 새 키에서도 모델 조회 200, 실제 보완 요청 `quota_exceeded`를 확인했다. 원본 키와 제공자 응답의 민감 정보는 이 문서에 기록하지 않는다.

검증: 보완·파이프라인·API·크롤러 분리 검사 46건 통과, Next TypeScript 검사와 프로덕션 빌드 통과. 전체 검사에서는 324건 통과·10건 실패했다. 그중 1건은 구형 Vite 프론트에서 `추천 이유·전성분 확인` 요소를 찾지 못한 타임아웃이며, 나머지 9건은 다른 브라우저 검사와 함께 실행할 때의 크롤러 `asyncio.run()` 이벤트 루프 충돌이다. 크롤러는 위 분리 실행에서 통과했다. 해당 구형 UI와 테스트 실행 환경은 이번 변경 범위에 포함하지 않았다.

브라우저 검사 세 파일을 제외한 전체 백엔드 검사도 302건 통과했다.

실제 Next 문진(민감성/이마 번들거림/지성/데일리/손/제외 없음)에서는 로컬 글리세린 후보를 유지하면서 피지 관리 근거를 보완 대상으로 판정하고, 검색 실패 안내까지 표시하는 것을 확인했다. 화면 기록: `on-derma-next/docs/integration-2026-11-15/gemini-quota-fallback.png`.

공식 문서: https://aistudio.google.com/docs/google-search , https://aistudio.google.com/docs/structured-output , https://aistudio.google.com/docs/get-started

## 추가 원인 확인 및 AI 모드 직접 확인

2026-11-15 Chrome의 AI Studio에서 선택된 무료 프로젝트의 실제 한도를 확인했다. Gemini 3.8 Flash 일반 생성은 RPM 5 / TPM 250K / RPD 20으로 표시됐지만, 도구 항목의 `Gemini 3 and newer / 검색 그라운딩`은 RPD `0 / 0`이었다. 따라서 일반 모델 요청 가능 여부와 검색 도구 허용량을 구분해야 한다. 429라는 상태만으로 일일 사용량을 이미 소진했다고 단정한 설명은 불충분했다. 공식 가격표에서도 해당 계열 검색 그라운딩은 무료 등급에서 미제공으로 안내된다.

새 키로 검색 없는 Gemini 3.5 Flash Lite Interactions 요청은 HTTP 200과 `OK`를 반환했고, Gemini 3.8 Flash + Google Search 요청은 HTTP 429를 반환했다. 동일 모델의 검색 없는 최소 요청은 20초 제한에서 타임아웃이므로 성공으로 기록하지 않는다. 진단 응답은 `data/reports/gemini-429-search-comparison.json`에 저장했다.

사용자가 요청한 Google 검색 AI 모드도 Chrome에서 직접 확인했다. 기존 문헌 대화에 새 질문을 제출하자 논문 요약과 PubMed 링크를 반환했다. JSON 전용 형식을 요청했지만 실제 답변은 일반 문장이었다. 429 원인을 묻는 긴 질문은 제목에서 끊겼고, 짧게 재요청했을 때는 웹 검색 결과 목록을 반환했다. 따라서 AI 모드가 실제 검색에 사용 가능하다는 점과, JSON 응답 형식·항상 완결된 답변을 보장한다는 주장을 구별한다. Google 검색 AI 모드를 백엔드의 공식 API로 연결했다는 뜻은 아니다.

AI 모드 직접 확인 기록은 `research/google-ai-mode-2026-11-15/ai-mode-live-check.txt` 및 같은 이름의 PNG에 보관했다. API와 AI 모드를 혼동해 설명하지 않는다.
