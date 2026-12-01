# Gemma 4 12B 분리 실험

2026-10-24, `on-derma`에서 `on-derma-gemma`로 분리한 복사본입니다. 원본의 소스·설정은 변경하지 않습니다.

## 복사 및 실행 범위

- 코드, 전처리 자료, Chroma 검색 인덱스, 실제 올리브영 상품 DB를 복사했습니다.
- SQLite backup API로 DB를 복사하고 복사본의 상담·계정·로그인 기록만 비웠습니다.
- Python 가상 환경은 복사본에 새로 만들고 기존 `uv.lock`으로 설치했습니다.
- 이전 Qwen 어댑터·학습 실험·제출물·캐시는 제외했습니다. 해당 파일은 원본에 그대로 있습니다.
- 생성 모델은 `mlx-community/gemma-4-12B-it-4bit`, 로컬 가중치는 `models/gemma-4-12B-it-4bit`입니다.
- `ADAPTER_PATH`는 비어 있습니다. Gemma 모델과 fallback을 같은 경로로 지정해 다른 모델로 조용히 전환하지 않습니다.
- 서버 포트는 8010입니다. 브라우저 주소가 다르므로 원본 8000 포트와 브라우저 저장소도 분리됩니다. DB와 파일 경로는 복사본 안에 있습니다. 같은 호스트의 쿠키는 포트로 격리되지 않으므로, 복사본의 상담·인증·OAuth 쿠키는 `on_derma_gemma_` 이름을 사용합니다. 원본 쿠키를 덮어쓰거나 삭제하지 않는지 시험합니다.
- 이미지·음성 모델 기능은 사용하지 않으며 MLX-LM의 Gemma 4 텍스트 추론 경로를 사용합니다.

## 실행

16GB 맥북에서는 두 생성 모델을 동시에 실행하지 마세요. 원본 Qwen 서버가 실행 중이면 그 터미널에서 Ctrl+C로 종료한 뒤 시작합니다.

```bash
cd '/Users/choegyeongseob/Documents/ChatGPT/캡스톤디자인(SW)/on-derma-gemma'
bash scripts/start_local.sh
```

접속: http://127.0.0.1:8010

프론트 개발 모드는 `cd frontend && npm run dev`로 실행하며 http://127.0.0.1:5174 에서 8010 API로 연결합니다. 터널 스크립트도 8010에 연결하도록 분리했습니다. 공개 터널은 이번 실험에서 실행하지 않았습니다.

원본을 다시 실행하려면 Gemma 서버를 먼저 종료하고 원본 폴더에서 `bash scripts/start_local.sh`를 실행합니다. 원본은 8000 포트와 Qwen 설정을 유지합니다.

## 초기 비교

결과는 `data/experiments/gemma-2026-10-24/`에 저장합니다. Qwen과 Gemma를 한 번에 하나씩 로드합니다.

```bash
# 비교용 Qwen도 복사본의 데이터와 코드로 실행합니다.
MODEL_PATH=mlx-community/Qwen3-4B-4bit FALLBACK_MODEL_PATH=mlx-community/Qwen3-4B-4bit \
  .venv/bin/python -m scripts.evaluate --limit 10 --output data/experiments/gemma-2026-10-24/qwen-baseline.jsonl

# 위 프로세스가 종료된 뒤 Gemma를 실행합니다.
.venv/bin/python -m scripts.evaluate --limit 10 --output data/experiments/gemma-2026-10-24/gemma-baseline.jsonl
```

위 명령은 초기 실행 기록입니다. 재실행할 때에는 `--output`에 새 파일명을 지정하여 기존 결과를 보존하세요.

평가는 같은 문진 10개, 같은 지식·상품 DB, 같은 검색/검증 코드, 같은 출력 상한과 seed로 수행합니다. 토크나이저는 모델마다 다릅니다. Qwen은 기존 생성 설정, Gemma는 제작사 권장 설정(temperature 1.0, top-p 0.95, top-k 64)을 사용하므로 **모델과 생성 설정을 묶은 비교**입니다. 크기만 바꾼 통제 실험이라고 해석하지 않습니다.

비사고 템플릿의 빈 thought 블록과 수정 대화 이력 보존을 토크나이저 실물로 확인했습니다. 빈 채널 접두사만 처리하며, 잘못된 JSON·근거·성분을 통과시키도록 검증을 완화하지 않습니다. 서버의 기존 문장 보완 횟수도 학습 개선으로 해석하지 않습니다.

자동 완료율은 답변 유용성이나 과학적 정확도 점수가 아닙니다. 실제 답변에서 문진 반영, 선택 도구, 구체적인 바르는 동작, 중복·순서, 성분 역할과 원문 근거의 일치, 제품 연결을 별도로 검토합니다. 이번에는 학습하지 않습니다.

## 기록

- `copy-manifest.json`: 원본 경로·복사 제외 범위·원본 코드 해시
- `model-download.json`: 실제 다운로드한 모델 revision
- `tokenizer-preflight.json`: 템플릿 및 수정 대화 검사
- `qwen-baseline.*`, `gemma-baseline.*`: 각 모델의 실제 결과·목록·지표
- `content-review.json`: 실제 답변 비교 후 작성하는 검토

모델 파일·DB·결과에는 `git add .`를 사용하지 말고 코드 변경만 선별합니다.

## 모델 문서

- https://huggingface.co/google/gemma-4-12B-it
- https://huggingface.co/mlx-community/gemma-4-12B-it-4bit
- https://github.com/ml-explore/mlx-lm

## 2026-10-24 초기 결과

| 항목 | Qwen3-4B 4bit | Gemma 4 12B IT 4bit |
|---|---:|---:|
| 개발 문진 자동 완료 | 10/10 | 10/10 |
| 응답 전체 시간 중앙값 | 12.80초 | 44.30초 |
| MLX 생성 최고 메모리 | 약 3.18GB | 약 8.07GB |
| 제품이 있는 문진 | 7/10 | 7/10 |
| 검수 DB·예산·제외 성분·링크 검사 위반 | 0건 | 0건 |

메모리는 MLX가 기록한 생성 시점 최고값이며 OS·검색 모델을 포함한 전체 시스템 사용량이 아닙니다. 응답 시간에는 검색과 재시도가 포함됩니다.

두 모델의 실제 최종 답변 20개와 Gemma 원문 출력 11개를 읽었습니다. Gemma가 컨실러 후 파우더 순서를 정리하거나 복합성의 유분/건조 부위를 나누고 중복된 손 사용 설명을 합친 사례가 있습니다. 하지만 제품명이 없는 모호한 단계, 컨실러 동작 반복, 검수 전 원본의 강한 효능 표현도 남아 있습니다. Gemma의 5번 문진은 첫 JSON 배열 닫기가 빠져 재시도했고, 3번 성분 설명은 기존 서버가 보완했습니다. 모델의 원문과 최종 화면을 구분해 기록했습니다.

이 결과는 **분리 환경에서 Gemma를 계속 시험할 수 있다는 판단**입니다. 전체 서비스 품질 우월성·임상 효능·독립 일반화·미세조정 개선을 입증한 결과가 아닙니다. 상세한 사례별 검토는 `data/experiments/gemma-2026-10-24/content-review.json`에 있습니다.

자동 시험은 비브라우저 213개, 브라우저 22개를 각각 실행했습니다. 원본 상담·로그인 쿠키를 보존하면서 복사본의 별도 쿠키를 사용하는 검사도 포함합니다.
