# ON.Derma · Gemma 4 12B 실험 복사본

실험 폴더: `on-derma-gemma` · 서버: http://127.0.0.1:8010 · 기본 모델: Gemma 4 12B IT 4bit · LoRA 미적용.

이 폴더의 설정·가상 환경·DB는 원본 `on-derma`와 분리되어 있습니다. 실행과 비교 결과는 [Gemma 실험 안내](docs/gemma-experiment.md)를 먼저 확인하세요. 원본 Qwen 서버와 동시에 생성 모델을 실행하지 않습니다.

피부유형은 홈·사이드바·문진에서 [바우만 원문 선정형 16문항 테스트](docs/skin-type-test.md)로 살펴볼 수 있습니다. 원문에서 축당 4문항을 선정·수정 번역하고, 주름 축은 관찰 대신 생활 이력으로 답하도록 구성했습니다. 원검사와 동등한 정확도를 검증한 공식 BSTI는 아닙니다. 16유형마다 서로 다른 캐릭터를 표시하며, 기존 그림체를 유지하고 보습 소품·은은한 윤기·볼빛·작은 점·잔주름으로 네 축의 결과를 가볍게 표현합니다. 이전 버전 응답도 보존합니다.

아래는 복사 시점의 서비스 기능 설명입니다. 과거 Qwen 실험 결과는 원본 폴더에 보존했습니다.

# ON.Derma

채팅 문진 → 로컬 메이크업 가이드 → 스킨케어 성분 근거 → 실제 올리브영 제품 전성분 대조를 연결하는 웹서비스입니다.

React·TypeScript·CSS Modules / FastAPI·Pydantic / MLX-LM·Qwen3 / Sentence Transformers·Chroma / SQLite·SQLAlchemy / Playwright·BeautifulSoup를 사용합니다. 외부 생성 모델 API와 Tavily는 사용하지 않습니다. 모델과 임베딩의 첫 다운로드에는 인터넷이 필요하며, 이후 생성과 검색은 맥북에서 실행됩니다.

실제 구현·수집·시험 범위와 남은 작업은 [구현 상태](docs/implementation-status.md)에 기록합니다.

## 설치

Apple Silicon macOS, Python 설치용 Python 3, Node 22.12 이상이 필요합니다. Python 3.11은 uv가 설치합니다.

이 디렉터리에서 실행합니다.

```bash
bash scripts/setup.sh
[ -f .env ] || cp .env.example .env
```

원본 데이터가 부모 폴더에 있으면 자동으로 찾습니다. 다른 위치라면 `.env`의 `MAKEUP_DATA_PATH`, `SKINCARE_DATA_PATH`에 경로를 지정하세요. 다른 원본 데이터 폴더는 읽지 않습니다.

## 실제 데이터 준비

```bash
.venv/bin/python -m scripts.data
.venv/bin/python -m scripts.build_index --rebuild
```

형식 확인용 부분 실행은 `scripts.data --limit 1000`입니다. 제한 값은 데이터별로 적용되며, 표본 분포는 전체 분포와 다를 수 있습니다.

- `data/processed/knowledge.jsonl`: 검색·학습 후보.
- `data/processed/heldout.jsonl`: 평가용 원천 사례. 검색·학습에 들어가지 않습니다.
- `data/processed/issues.jsonl`: 불명확한 출처·라벨·읽기 오류의 원본 위치.
- `data/reports/audit.json`: 기록 수·고민 분포·품질 상태.
- `storage/index_manifest.json`: 인덱스 버전과 구축 범위.

폴더명이 아니라 실제 고민 필드를 사용합니다. 같은 사례 ID로 분할하며 중복 답변을 제거합니다. `usable`은 형식 검사 통과를 의미하며 과학적 효능 검증 완료를 뜻하지 않습니다. `needs_review`는 인덱스에서 제외합니다. 직접 검수한 ID의 JSON 배열을 `--reviewed-ids`로 전달하면 `reviewed` 상태로 사용할 수 있습니다.

실제 논문과 연결되지 않는 출처를 확인한 기록은 `data/catalog/knowledge_exclusions.json`에 이유와 확인 URL을 남깁니다. 이 목록은 데이터 재변환이나 `--reviewed-ids`로 자동 해제되지 않습니다. 인덱스 갱신은 현재 사용 가능한 기록에서 사라진 조각과 DB 기록을 삭제하고 해당 근거가 포함된 저장 분석도 철회합니다. 제외 상태를 바꿀 때는 출처와 답변을 다시 검수해야 합니다. DOI·PMID가 존재하는 것과 답변의 성분 효능을 뒷받침하는 것은 별개입니다.

데이터와 성분 사전이 수정되면 서버를 멈춘 뒤 전처리와 `--rebuild`를 다시 실행하세요. 임베딩 모델이 변경되면 반드시 재구축해야 합니다.

메이크업 검색은 문진에서 선택하지 않은 퍼프·브러시가 포함된 답변을 제외합니다. 스펀지·스폰지와 브러쉬·붓 표기도 같은 도구로 검사합니다. 메타데이터만 갱신할 때는 서버를 멈추고 `scripts.build_index`를 실행하면 기존 벡터를 재사용합니다.

## 올리브영 상품 수집

서버·DB 없이 별도로 실행해 파일로 저장하려면 [단독 크롤러 안내](standalone/README.md)를 사용합니다. `standalone/` 폴더만 복사할 수 있으며 스킨케어 6개 제품군을 선택할 수 있습니다.

```bash
.venv/bin/python standalone/oliveyoung_skincare_crawler.py --categories cream serum --limit 100 --pages 5
```

목록 URL은 실제 올리브영에서 연 제품군 목록·검색 URL을 지정합니다. 상세 URL도 직접 지정할 수 있습니다.

```bash
.venv/bin/python -m scripts.crawl --category cream --list-url '실제 올리브영 목록 URL' --limit 200
.venv/bin/python -m scripts.crawl --category cream --list-url 'https://www.oliveyoung.co.kr/store/display/getMCategoryList.do?dispCatNo=100000100010015' --limit 100 --pages 5 --headed
.venv/bin/python -m scripts.crawl --category serum --list-url 'https://www.oliveyoung.co.kr/store/display/getMCategoryList.do?dispCatNo=100000100010014' --limit 100 --pages 5 --headed
.venv/bin/python -m scripts.products list
```

`--category serum`은 세럼·앰플입니다. `--headed`는 일반 브라우저 창을 사용합니다. 이 환경에서는 헤드리스 요청에 HTTP 403이 있었지만 일반 브라우저 창에서는 실제 목록과 상품 상세·전성분을 수집할 수 있었습니다. 접근 제한은 우회하지 않으며 401/403/429와 확인 페이지를 실패로 기록합니다. 종료된 상품과 일반 홈페이지는 상품으로 저장하지 않습니다.

수집 원문과 실패 보고서는 `data/raw/oliveyoung/`에 저장합니다. 상품은 goodsNo·옵션 기준으로 갱신하고, 수집한 상품은 검수 전 추천에 사용하지 않습니다. 특히 기획·증정·세트는 본품 성분을 직접 대조해야 합니다.

목록 수집은 이미 전성분·가격을 확보한 상품을 건너뜁니다. 갱신할 때는 `--refresh`를 추가합니다. 상세 URL을 직접 지정하면 기존 상품을 갱신합니다. 여러 제형의 전성분은 `ingredient_formulas`에 구분해 저장하고, `--variant '본품 구분명'`으로 확인한 성분표만 선택할 수 있습니다. 합쳐진 성분표는 검수 승격을 거부합니다.

처음 10개는 가격·본품·용량·전성분·링크를 실제 화면과 비교하고, 검수한 상품 ID만 승격하세요.

```bash
.venv/bin/python -m scripts.audit_products --id '확인할상품ID:default'
.venv/bin/python -m scripts.products verify --id '확인한상품ID:default'
.venv/bin/python -m scripts.audit_ingredients
```

`audit_products`는 일반 브라우저에서 상품정보 제공고시를 열어 저장된 이름·표시 판매가·용량·전성분과 대조합니다. 결과와 성분표 화면은 `data/reports/product-audit.json`과 같은 폴더에 저장하며, DB를 수정하거나 상품을 자동 승인하지 않습니다. `--id`를 여러 번 지정할 수 있고 `--output`으로 보고서 경로를 바꿀 수 있습니다. 가격이 바뀌었다면 해당 URL을 다시 수집하고 대조한 뒤 승인합니다. 원문의 오기, 본품·증정품 구분, 제품군, 사용 주의사항은 보고서를 읽고 별도로 검토합니다.

접근 가능한 원문에서 확인한 상품을 JSON 배열로 등록하는 경로도 있습니다.

```bash
.venv/bin/python -m scripts.products import --file 확인한상품.json
```

필수 필드: `id`, `goods_no`, `name`, `category`, `oliveyoung_url`. 추천에 필요한 추가 필드: `price`, `ingredients_raw`, `ingredient_source_url`. 선택 필드: `variant`, `brand`, `volume`, `image_url`, `checked_at`. 가져온 상품은 검수 대기 상태이며 파일의 수집 시각을 유지합니다. 시각이 없을 때만 가져온 시각을 기록합니다. 수정한 본품·옵션의 정보와 링크가 같은 제품을 가리키는지 검수합니다.

`data/catalog/ingredient_aliases.json`은 이름만 연결하는 사전입니다. 유도체·다른 추출물·다른 종류의 알코올을 같은 성분으로 처리하지 않습니다. 효능 사전으로 쓰지 않습니다. 사전에 없는 추천 성분은 모델 출력 검증에서 거부합니다.

## 실행

`.env`의 `AI_ENABLED=true`로 변경하고 실행합니다. 인덱스가 없거나 모델 로드가 실패하면 서버는 상태를 표시하고 생성 요청을 거절합니다. AI 없이 화면·문진을 확인하려면 `AI_ENABLED=false`로 둡니다.

```bash
bash scripts/start_local.sh
```

접속: http://127.0.0.1:8000 · API 문서: http://127.0.0.1:8000/docs

개발할 때는 서버와 Vite를 각각 실행합니다.

```bash
.venv/bin/uvicorn backend.main:app --host 127.0.0.1 --port 8000
# 별도 터미널에서
cd frontend
npm run dev
```

채팅 문진은 피부 고민·화장 불편함·피부 타입·목적·도구·제외 성분의 6개 질문으로 구성합니다. 제형과 가격은 미리 선택하지 않습니다. 문진을 확정하면 가이드와 관련 성분을 먼저 생성하고, 화면은 2초 간격으로 상태를 확인합니다. 결과에서 제형(크림/세럼·앰플)과 가격을 선택하면 `POST /api/sessions/{id}/products`가 기존 가이드·근거를 유지하고 실제 상품만 조회합니다. 가격·제형 변경은 모델을 호출하지 않습니다. 고민·목적·피부 타입·도구를 바꾸면 검색·생성부터 수행하고 제품 조건을 다시 선택합니다. [변경 내용과 시연 준비](docs/guide-first-flow.md).

현재 문진의 고민 선택지는 두 데이터에서 연결할 수 있는 여드름·민감성·붉어짐·색소침착·모공·주름·탄력입니다. 건조함은 피부 타입과 화장 불편함에서 수집합니다. 건조를 별도 주요 고민으로 처리할 메이크업 유형 자료는 현재 데이터에 없습니다.

상담 소유는 HttpOnly 쿠키로 확인합니다. 이메일·비밀번호 회원가입과 카카오·네이버·Google 로그인을 지원하며, 로그인 시 현재 비회원 상담을 해당 계정에 연결합니다. 로그인 세션은 7일, 상담 내용은 생성 시점부터 24시간 동안 유지합니다. 새로고침 후 현재 상담을 복구하고, 재로그인 시 최근의 만료되지 않은 상담을 불러옵니다. 새 가이드 만들기는 별도 상담을 생성합니다. 내려받기는 사용자가 실행하는 Markdown 파일 저장입니다.

로그인 화면은 `http://127.0.0.1:8000/?view=login`, 회원가입은 `?view=signup`입니다. 첫 화면과 헤더에서 로그인으로 이동하며 비회원 이용도 가능합니다. [화면·인증 흐름](docs/frontend-flow.md)에 구현 범위와 검사 내용을 기록했습니다. 간편 로그인은 각 개발자 콘솔에서 앱을 등록하고 `.env`에 키를 설정하면 활성화됩니다. 정확한 콜백 주소와 설정 순서는 [OAuth 설정 안내](docs/oauth-setup.md)에 있습니다.

## 외부 접속

Cloudflare 공식 `cloudflared`를 설치하거나 `.bootstrap/cloudflared`에 두고, 로컬 서버를 실행한 상태에서 다음을 실행합니다.

```bash
bash scripts/start_tunnel.sh
```

출력된 임시 HTTPS 주소로 접속합니다. 주소는 다시 실행하면 변경되며 맥북·서버·터널이 켜져 있어야 합니다. Quick Tunnel의 SSE 제한 때문에 폴링을 사용합니다. HTTPS 요청에서는 상담 쿠키에 Secure 속성을 자동으로 설정합니다. HTTPS 전용 환경에서는 `SECURE_COOKIES=true`로 강제할 수 있습니다. 로컬과 공개 주소 사이의 상담 쿠키는 공유되지 않습니다.

임시 터널이 만료되어 로그에 `Tunnel not found`가 반복되면 해당 터널을 종료하고 `start_tunnel.sh`를 다시 실행하세요. 새 주소에서 접속을 확인합니다. 이 경우 로컬 서버와 데이터는 그대로 사용할 수 있지만, 이전 공개 주소의 브라우저 상담 정보는 새 주소로 공유되지 않습니다.

## 평가와 학습

```bash
.venv/bin/pytest -q
.venv/bin/python -m scripts.run_case data/evaluation/example-profile.json --output data/evaluation/results/example.json
.venv/bin/python -m scripts.evaluate --generate-cases
.venv/bin/python -m scripts.evaluate_retrieval
.venv/bin/python -m scripts.evaluate --limit 10
# 서버가 이미 실행 중이라면 같은 모델을 재사용합니다.
.venv/bin/python -m scripts.evaluate --limit 10 --api-url http://127.0.0.1:8000
.venv/bin/python -m scripts.check_evaluation
.venv/bin/python -m scripts.check_live_browser --base-url http://127.0.0.1:8000
```

고정 평가 입력은 50개입니다. 실행 시 승인된 상품 목록도 `.catalog.json`으로 저장하고 해시·상품 수를 생성 설정과 함께 기록합니다. 평가 중 상품 DB를 갱신하지 말고, 기본 모델과 LoRA 비교에서는 같은 상품 목록을 유지합니다. 검색 20건의 원본 추적·평가용 사례 제외를 자동 검사하고 관련성은 검수 칸에 직접 기록합니다. 생성 결과에서도 조건 반영과 사실 오류는 직접 검수합니다. 자동 완료율을 내용 품질 점수로 보고하지 않습니다. 검수되지 않은 상품은 실제 추천 평가에 사용하지 않습니다.

상품 후보가 없는 실제 웹 흐름은 `scripts.check_live_browser --allow-empty-products`로 검사할 수 있습니다. 기본 실행은 상품 표시도 필수로 검사합니다. 제외된 출처를 포함한 과거 평가 결과를 현재 품질 결과로 사용하지 말고, 지식 인덱스와 상품 목록을 고정한 뒤 다시 평가하세요.

전체 생성 평가에는 `--limit 50`을 사용합니다. `check_evaluation`은 저장된 결과를 DB와 대조해 예산·제외 성분·제품군·상품 링크·근거·도구 조건을 검사합니다. `check_live_browser`는 실행 중인 실제 모델과 상품을 사용해 문진→결과→제품 비교→새로고침→예산 변경→추가 질문→파일 저장을 확인하고, `data/reports/`에 결과와 화면을 남깁니다. 두 검사는 과학적 효능이나 사용자 만족도 검증을 대신하지 않습니다.

메이크업 기록마다 실제 문진과 단계별 정답 가이드를 검수한 JSON 배열을 준비한 후 학습합니다. 각 항목은 `record_id`, `profile`(API 문진 형식), `guide`(API 가이드 형식)를 포함합니다. 가이드의 근거는 해당 메이크업 기록 ID만 사용하며 성분 후보는 비웁니다. 원본 답변 전체를 정답으로 복사하지 않습니다.

16GB 맥북에서는 학습과 직접 실행하는 모델 비교 전에 서비스 서버를 종료해 모델 메모리를 확보하세요. 직접 평가 명령은 각각 모델을 로드합니다. 실행 중인 서버를 평가할 때는 `--api-url`을 사용하고, 어댑터 비교용 서버는 `.env`의 `ADAPTER_PATH`를 변경한 뒤 재시작합니다.

```bash
.venv/bin/python -m scripts.prepare_sft --reviewed-examples 검수한문진가이드.json
.venv/bin/python -m scripts.train_lora --dry-run
.venv/bin/python -m scripts.train_lora
.venv/bin/python -m scripts.evaluate --limit 50
.venv/bin/python -m scripts.evaluate --limit 50 --adapter adapters/makeup
```

학습 사례의 원천 ID로 train/valid/test를 분리합니다. 검수하지 않은 사례와 평가용 heldout은 학습하지 않습니다. 스킨케어 생성 CoT, 가격, 링크를 학습 정답에 넣지 않습니다. 기본 설정은 batch 1 / sequence 1024 / rank 8 / last 4 layers / learning rate 1e-4 / 300 iterations입니다.

설정은 `configs/lora-makeup.yaml`, 입력 예시는 `examples/reviewed_makeup.example.json`에 있습니다. [LoRA 실행 안내](docs/lora-training.md)에 검수 데이터 작성·이어 학습·테스트·기본 모델 비교·웹 적용 방법을 정리했습니다. `dry-run`은 모델 가중치 학습 없이 토크나이저와 데이터만 검사합니다. `manifest.json`의 파일 해시와 분할을 대조하여 수정된 파일·원천 사례 중복·동일 대화 중복을 차단합니다.

학습 전 실제 토큰 수를 검사하며 1024토큰을 넘는 문진·자료·정답이 있으면 중단합니다. 정답이 잘린 상태로 조용히 학습하지 않습니다. 생성은 temperature 0.2 / top-p 0.8 / top-k 20 / 최초 seed 42, 형식·조건 검증 실패 시 seed 43으로 한 번 재생성합니다. 검증 실패한 문장을 다음 생성의 예시로 넣지 않습니다. 사용자가 실패 후 다시 요청하면 같은 문진의 실패 횟수에 따라 시작 seed를 44·46 순서로 바꿉니다. 문진을 변경하면 42부터 시작하며, 재시도에서도 동일한 조건·근거 검증을 적용합니다.

선택 도구가 빠졌을 때는 검색 원문에서 실제 도구 적용 구절을 찾아 재생성 요청에 강조합니다. 그 재생성에서 해당 도구를 사용하는 단계는 인용한 근거의 원문 구절로 보완하고 안내 문구를 표시합니다. 원문과 단계의 근거가 연결되지 않으면 실패로 처리합니다. 이는 근거 ID만 확인하는 검사로 문장 전체의 논리·효능을 보장할 수 없다는 한계를 줄이기 위한 제한된 보완이며, 일반 생성 결과의 내용 검수는 여전히 필요합니다.

두 평가 결과의 `review.condition_reflection`을 0~2점, `review.factual_errors`를 오류 수로 검수한 뒤 비교합니다.

```bash
.venv/bin/python -m scripts.compare_models data/evaluation/results/baseline.jsonl data/evaluation/results/adapter.jsonl
```

조건 반영이 개선되고 오류·실패가 증가하지 않으며 처리 시간 중앙값이 1.2배 이내인 경우만 `.env`의 `ADAPTER_PATH=adapters/makeup`을 적용합니다. 학습 및 사용자 5명 시험은 실행·검수 전 완료된 것으로 표시하지 않습니다.

## 구조

- `frontend/`: 채팅 문진·가이드·성분·제품 비교·저장.
- `backend/`: API 계약·SQLite·임시 상담·분석 큐.
- `ai/`: 검색·로컬 생성·출력 검증·성분 매핑·제품 선정.
- `scripts/`: 데이터 감사·인덱스·상품 수집·검수·평가·학습·실행.
- `tests/`: 조건·근거·파서·상담 소유·만료·복구 시험.

첫 추천은 `/api/sessions/{id}/analyses`가 반환한 작업 ID로 조회합니다. 결과는 `profile`, `guide`, `products`, `evidence`, `metrics`, `product_notice`를 포함합니다. 제품 추천은 검수 상태·제품군·예산·제외 성분·관련 성분 일치를 코드에서 검사하며 최대 3개를 반환합니다. 없는 후보를 만들거나 조건을 자동 완화하지 않습니다.

## 출처

본 프로젝트는 제공받은 두 데이터셋과 ON.Derma 시안을 기반으로 직접 작성했습니다. 참고 저장소 코드를 복사하지 않았습니다. 데이터 원본의 사용 조건은 별도로 적용됩니다.

- [MLX-LM](https://github.com/ml-explore/mlx-lm)
- [Qwen3](https://huggingface.co/Qwen/Qwen3-4B)
- [한국어 임베딩](https://huggingface.co/jhgan/ko-sroberta-multitask)
- [Playwright](https://playwright.dev/python/docs/library)
- [Cloudflare Quick Tunnel](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/)
