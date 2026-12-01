# ON.Derma LoRA 실행 방법

현재 실행: 데이터셋 기준의 공통 입력과 메이크업·스킨케어 연결 학습으로 다시 구성했습니다. 4,663개 중 학습 3,653개이며, `configs/lora-linked-2026-10-17.yaml`과 `data/training/lora-linked-2026-10-17/job/`을 사용합니다. [최신 구성과 실행 상태](lora-linked-2026-10-17.md). 아래 1차 구성·평가 기록과 구분합니다.

LoRA는 메이크업 가이드의 문진 반영과 출력 형식을 학습합니다. 성분 효능 검색과 상품 선정은 RAG·성분 사전·Python 추천 코드가 담당합니다. 크롤링한 상품명·가격·링크를 정답으로 학습하지 않습니다.

2026-10-17 소규모 30개 파일럿은 사용자 요청에 따라 중단했습니다. `adapters/makeup-2026-10-17/`의 100·200회 체크포인트와 마지막 저장 가중치를 보존하며, 확대 학습은 그 가중치를 이어 쓰지 않고 기본 모델에서 새로 시작합니다.

2026-10-17 추가 확인: 확대 학습과 중단 평가를 모두 완료했습니다. 최종 모델은 20개 중 6개 실패·상품 선정 5개로 기본 모델(실패 0개·상품 선정 13개)보다 악화되어 채택하지 않습니다. [전체 비교와 다음 학습 보완점](lora-comparison-2026-10-17.md).

## 2026-10-17 부분 발췌 데이터 확대 학습

완벽한 답변만 선별하는 대신 답변 안의 쓸 만한 문장·절을 살립니다. `scripts.prepare_makeup_fragments`는 치료·성분 효능·연구 주장, 무관한 내용과 고아 문맥을 제외하고 메이크업 제품·양·바르는 동작을 발췌합니다. 명시적인 도구 대안(손끝이나 퍼프)만 선택한 도구로 좁힙니다. 원문의 서로 떨어진 문장을 `reference_excerpts`로 보존하므로 제외한 중간 문장을 다시 학습 입력에 넣지 않습니다. 규칙에 따른 정제이며 전문가가 전수 검수한 정답으로 표현하지 않습니다.

- 입력 메이크업 원문 8,150개 → 활용 가능한 발췌 구절 12,260개를 감사용 풀에 저장.
- 원문 3,467개에서 학습 대화 3,467개 구성. 별도 도구 변형으로 개수를 부풀리지 않습니다.
- 학습 2,733 / 검증 400 / 시험 334. 원천 사례 2,541개를 그룹별로 분리해 서로 겹치지 않게 합니다. 기존 별도 평가 원천은 포함하지 않습니다.
- 대화당 실제 Qwen 토큰 최대 1,014(허용 1,024). 길이가 넘으면 문장을 통째로 줄여 정답이 중간에 잘리지 않게 합니다.
- 설정: `configs/lora-fragments-2026-10-17.yaml`. Qwen3-4B 4bit, 마지막 4개 레이어, rank 8, 배치 1, 학습률 5e-5, **2,733회 업데이트(학습 사례 전체 1 epoch)**. 500회마다 체크포인트, 250회마다 검증 40배치, 종료 후 시험 전체 평가.
- 데이터: `data/training/lora-fragments-2026-10-17/filtered-examples.json`, `fragment-pool.jsonl`, `extraction-report.json`, `sft/manifest.json`. 원본 파일은 수정하지 않습니다.
- 독립 실행: `scripts/run_lora_job.py --config configs/lora-fragments-2026-10-17.yaml --job-dir data/training/lora-fragments-2026-10-17/job --server-pid <실제 서버 PID> --max-hours 12`. 기존 작업이 실행 중이면 새로 실행하지 않습니다.
- 작업 폴더 `job/`의 `status.json`, `launch.json`, `launcher.log`, `training.log`에서 상태·실제 PID·진행 횟수를 확인합니다. caffeinate와 분리된 프로세스로 채팅 사용량과 별개로 실행합니다.
- 학습 후 기본 모델·500회·최종 어댑터를 같은 문진 20개로 비교합니다. `baseline.jsonl`, `step500.jsonl`, `final.jsonl`, `comparison.json`을 남기며 자동 지표만으로 서비스 어댑터를 교체하지 않습니다.
- 메이크업 가이드 중심의 학습이므로 성분 빈 목록으로의 편향 여부도 비교합니다. 성분 효능 자체는 스킨케어 RAG에서 가져옵니다. Loss 감소와 규칙 검사 통과만으로 사실 정확성·효능 타당성을 주장하지 않습니다.
- 메모리 확보를 위해 진행 중인 분석이 없는 기존 서버를 종료하고 작업 종료 시 기존 설정으로 재시작합니다. 학습 중 웹 상담은 사용할 수 없습니다. 실패·시간 초과 시 저장된 체크포인트를 남깁니다. 총 실행 상한은 12시간이며 5시간 확인 예약은 이 상한과 별개입니다.
- 같은 작업 폴더의 OS 파일 잠금으로 중복 실행을 막습니다. 상태 파일과 실제 PID를 함께 확인합니다. 맥북을 켜 두고 전원과 덮개 상태를 유지해야 합니다.

재생성과 사전 검사:

```bash
.venv/bin/python -m scripts.prepare_makeup_fragments
.venv/bin/python -m scripts.train_lora --config configs/lora-fragments-2026-10-17.yaml --dry-run
```

실행 중에는 데이터·설정을 재생성하거나 수정하지 않습니다. 각 사례의 원문 발췌 일치, 성분 후보·근거 ID·선택 도구, JSON 형식, 파일 해시와 그룹별 분할을 검사합니다.

## 1. 검수 데이터 작성

`examples/reviewed_makeup.example.json`을 복사해 실제 기록 ID와 검수 내용을 넣습니다. 템플릿의 가짜 ID는 학습할 수 없습니다. 각 항목은 `record_id`, `profile`, `guide`입니다. 선택 항목 `reference_excerpt` 또는 여러 문장의 `reference_excerpts`는 해당 원문에서 그대로 발췌한 문장입니다. 긴 검색 자료를 줄일 때 사용하며 정답 가이드를 자동으로 자르지 않습니다.

실제 메이크업 ID는 `data/processed/knowledge.jsonl`에서 확인합니다. `heldout.jsonl`은 사용하지 않습니다. 목적·불편함·도구에 맞는 단계를 정답으로 작성하고, 근거는 그 메이크업 기록 ID만 사용합니다. `ingredient_candidates`는 비웁니다. 같은 원천 사례는 하나의 분할에만 들어갑니다. train/valid/test에 각각 사례가 필요하므로 한두 개만 검수해서는 학습 준비가 끝나지 않습니다.

프로젝트 폴더에서:

```bash
.venv/bin/python -m scripts.prepare_sft --reviewed-examples 검수한문진가이드.json
.venv/bin/python -m scripts.train_lora --dry-run
```

`prepare_sft`가 `data/sft/train.jsonl`, `valid.jsonl`, `test.jsonl`, `manifest.json`을 만듭니다. `dry-run`은 실제 Qwen 토크나이저로 길이·정답 토큰·분할 중복·파일 변경을 검사하며 모델 학습은 하지 않습니다. 결과는 `data/reports/lora-preflight.json`에 저장됩니다. 검수 후 파일이 바뀌거나 1,024토큰을 넘으면 중단합니다. 검수한 입력·정답을 수정한 후 다시 준비하세요.

## 2. 학습

`configs/lora-makeup.yaml`에서 설정을 바꿀 수 있습니다. 초기 설정은 Qwen3-4B 4bit / 배치 1 / 길이 1,024 / rank 8 / 마지막 4개 레이어 / 학습률 0.0001 / 300회입니다. Prompt는 손실 계산에서 제외하고 assistant 정답을 학습합니다. Gradient checkpointing을 사용합니다.

16GB 맥에서는 서버 터미널에서 Ctrl+C로 모델 서버를 먼저 종료하고 실행하세요.

```bash
.venv/bin/python -m scripts.train_lora
```

100회마다 체크포인트를 저장하고 학습 종료 후 test 데이터의 loss·perplexity를 측정합니다. 최종 파일은 `adapters/makeup/adapters.safetensors`, `adapter_config.json`입니다. Loss가 감소하는 것만으로 가이드의 정확성이 개선됐다고 판단하지 않습니다.

새 버전·이어 학습·어댑터 테스트:

```bash
.venv/bin/python -m scripts.train_lora --adapter-path adapters/makeup-v2
.venv/bin/python -m scripts.train_lora --resume adapters/makeup/adapters.safetensors
.venv/bin/python -m scripts.train_lora --test-only
```

이어 학습은 가중치에서 시작하며 optimizer 상태와 학습 횟수는 새로 시작합니다. 모델·rank·레이어 설정이 맞는지 검사합니다. 새 학습은 기존 최종 어댑터를 덮어쓰지 않습니다.

## 3. 비교와 웹 적용

현재 기본 모델 평가에는 출처를 제외한 뒤 실행한 50개 결과가 있습니다. 비교용 평가는 같은 코드·지식 인덱스·상품 목록을 유지해야 합니다. 서버를 종료한 상태에서 기본 모델과 어댑터를 차례대로 평가합니다.

```bash
.venv/bin/python -m scripts.evaluate --output data/evaluation/results/lora-comparison-baseline.jsonl
.venv/bin/python -m scripts.evaluate --adapter adapters/makeup --output data/evaluation/results/adapter.jsonl
.venv/bin/python -m scripts.check_evaluation data/evaluation/results/adapter.jsonl
```

두 결과 파일의 `review.condition_reflection`(0~2)과 `review.factual_errors`를 직접 검수한 뒤:

```bash
.venv/bin/python -m scripts.compare_models data/evaluation/results/lora-comparison-baseline.jsonl data/evaluation/results/adapter.jsonl
```

조건 반영이 개선되고 사실 오류·실패가 늘지 않으며 처리 시간 중앙값이 기본 모델의 1.2배 이내일 때 적용합니다. `.env`에 `ADAPTER_PATH=adapters/makeup`을 넣고 서버를 다시 실행하면 기존 로컬 모델 로더가 어댑터를 불러옵니다. `ADAPTER_PATH=`로 비우면 기본 모델로 돌아갑니다.
