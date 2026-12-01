import argparse
import json
from pathlib import Path
import statistics


def summary(path):
    rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    successful = [r for r in rows if r["status"] == "completed"]
    if not successful or any(r.get("review", {}).get("condition_reflection") is None or r.get("review", {}).get("factual_errors") is None for r in successful):
        raise ValueError("성공 사례의 condition_reflection(0~2)과 factual_errors를 검수한 뒤 비교하세요.")
    return {"ids": [r["case_id"] for r in rows], "profiles": [r["profile"] for r in rows], "configs": [r["run_config"] for r in rows], "evidence": {r["case_id"]: sorted(e["record_id"] for e in r["result"]["evidence"]) for r in successful}, "reflection": statistics.mean(r["review"]["condition_reflection"] for r in successful), "factual_errors": sum(r["review"]["factual_errors"] for r in successful), "failures": len(rows) - len(successful), "median_seconds": statistics.median(r["seconds"] for r in rows)}


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("baseline", type=Path)
    p.add_argument("adapter", type=Path)
    a = p.parse_args()
    base, adapter = summary(a.baseline), summary(a.adapter)
    if base["ids"] != adapter["ids"] or base["profiles"] != adapter["profiles"]:
        raise ValueError("같은 평가 문진 목록으로 비교해야 합니다.")
    if base["configs"] != adapter["configs"] or any(base['evidence'][key] != adapter['evidence'][key] for key in base['evidence'].keys() & adapter['evidence'].keys()):
        raise ValueError("검색 근거와 생성 설정을 동일하게 유지해야 합니다.")
    adopt = adapter["reflection"] > base["reflection"] and adapter["factual_errors"] <= base["factual_errors"] and adapter["failures"] <= base["failures"] and adapter["median_seconds"] <= base["median_seconds"] * 1.2
    print(json.dumps({"baseline": base, "adapter": adapter, "adopt_adapter": adopt}, ensure_ascii=False, indent=2))
