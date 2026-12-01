"""Real local-model evaluation. Does not seed fake product data."""
import argparse
import hashlib
import json
from pathlib import Path
import statistics
import time

from ai.pipeline import Pipeline
from ai.local_model import SAMPLING
from backend.config import ROOT, settings
from backend.db import Product, make_database, product_dict
from backend.schemas import Profile


def cases():
    concerns = ["색소침착", "여드름", "붉어짐", "민감성", "모공"]
    for i in range(50):
        concern = concerns[i % len(concerns)]
        yield {"case_id": f"case-{i + 1:02}", "profile": {
            "concerns": [concern], "primary_concern": concern,
            "makeup_discomfort": ["화장이 들떠요", "금방 번들거려요", "자연스럽게 가리고 싶어요"][i % 3],
            "skin_type": ["건성", "지성", "복합성", "모름"][i % 4],
            "makeup_purpose": ["데일리", "비즈니스/공식행사"][i % 2], "tools": [["퍼프"], ["브러시"], ["손"]][i % 3],
            "product_category": ["cream", "serum"][i % 2], "budget": [20000, 30000, 50000, None][i % 4],
            "excluded_ingredients": [[], ["향료"], ["에탄올"]][i % 3],
        }}


def run(limit, adapter="", output=None, api_url="", skip=0):
    settings.adapter_path = adapter
    pipe = None if api_url else Pipeline(make_database(settings.resolved(settings.storage_path) / "on_derma.sqlite"))
    import httpx
    client = httpx.Client(base_url=api_url, timeout=30) if api_url else None
    if client:
        for _ in range(60):
            health = client.get('/api/health'); health.raise_for_status()
            state = health.json()['ai']
            if state == 'ready':
                break
            if state in ('failed', 'disabled'):
                raise ValueError('평가 전에 서버의 로컬 AI를 준비하세요.')
            time.sleep(1)
        else:
            raise ValueError('로컬 AI 준비 대기 시간을 초과했습니다.')
    manifest = settings.resolved(settings.storage_path) / "index_manifest.json"
    factory = make_database(settings.resolved(settings.storage_path) / "on_derma.sqlite")
    with factory() as db:
        catalog = [product_dict(product) for product in db.query(Product).filter(Product.status == 'verified').order_by(Product.id)]
    catalog_json = json.dumps(catalog, ensure_ascii=False, sort_keys=True)
    pipeline_hash = hashlib.sha256(b''.join((ROOT / 'ai' / name).read_bytes() for name in ('generate.py', 'guide_contract.py', 'source_parts.py', 'local_model.py', 'retrieval.py', 'ingredients.py', 'tools.py', 'pipeline.py', 'recommend.py'))).hexdigest()
    run_config = {"index_manifest_hash": hashlib.sha256(manifest.read_bytes()).hexdigest() if manifest.exists() else None, "pipeline_hash": pipeline_hash, "catalog_hash": hashlib.sha256(catalog_json.encode()).hexdigest(), "verified_products": len(catalog), "model": settings.model_path, "max_tokens": 1200, **SAMPLING, "seeds": [42, 43]}
    out = output or ROOT / "data/evaluation/results" / ("adapter.jsonl" if adapter else "baseline.jsonl")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.with_suffix('.catalog.json').write_text(catalog_json)
    rows = []
    with out.open("w") as stream:
        for case in list(cases())[skip:limit]:
            started = time.perf_counter()
            try:
                if client:
                    response = client.post('/api/sessions'); response.raise_for_status()
                    key = response.json()['id']
                    response = client.patch(f'/api/sessions/{key}/profile', json=case['profile']); response.raise_for_status()
                    response = client.post(f'/api/sessions/{key}/analyses'); response.raise_for_status()
                    job_id = response.json()['id']
                    for _ in range(180):
                        response = client.get(f'/api/analyses/{job_id}'); response.raise_for_status()
                        job = response.json()
                        if job['status'] in ('completed', 'failed'):
                            break
                        time.sleep(1)
                    if job['status'] != 'completed':
                        raise ValueError(job.get('error') or '분석 대기 시간 초과')
                    result = job['result']
                else:
                    result = pipe.run(Profile.model_validate(case["profile"]))
                row = case | {"status": "completed", "result": result, "seconds": time.perf_counter() - started,
                    "run_config": run_config,
                    "review": {"condition_reflection": None, "factual_errors": None, "notes": "목적·도구·불편함의 반영을 0/1/2점으로 검수"}}
            except Exception as exc:
                row = case | {"status": "failed", "error": str(exc), "seconds": time.perf_counter() - started, "run_config": run_config}
            rows.append(row)
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")
            stream.flush()
            print(case["case_id"], row["status"], round(row["seconds"], 2), flush=True)
    summary = {"count": len(rows), "completed": sum(r["status"] == "completed" for r in rows), "median_seconds": statistics.median(r["seconds"] for r in rows), "adapter": adapter}
    out.with_suffix(".summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    print(summary)
    if client:
        client.close()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--limit", type=int, default=50)
    p.add_argument("--adapter", default="")
    p.add_argument("--skip", type=int, default=0, help="앞의 N개 문진을 건너뛰고 별도 파일에 평가; --limit은 마지막 문진 번호")
    p.add_argument("--output", type=Path)
    p.add_argument("--api-url", default="", help="실행 중인 로컬 서버를 사용해 모델을 중복 로드하지 않음")
    p.add_argument("--generate-cases", action="store_true")
    args = p.parse_args()
    if args.generate_cases:
        out = ROOT / "data/evaluation/cases.jsonl"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text("".join(json.dumps(c, ensure_ascii=False) + "\n" for c in cases()))
        print(out)
    else:
        if args.api_url and args.adapter:
            p.error("API 평가의 어댑터는 서버 ADAPTER_PATH에서 설정하세요.")
        if not 1 <= args.limit <= 50:
            p.error("--limit은 1~50이어야 합니다")
        if not 0 <= args.skip < args.limit:
            p.error("--skip은 0 이상 --limit 미만이어야 합니다")
        run(args.limit, args.adapter, args.output, args.api_url, args.skip)
