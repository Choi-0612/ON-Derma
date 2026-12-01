"""Stream makeup JSON and both loose and archived skincare JSONL."""
import argparse
from collections import Counter
import hashlib
import json
from itertools import chain
from pathlib import Path
import re
import unicodedata
import zipfile

from backend.config import ROOT, settings

EXCLUSIONS = json.loads((ROOT / "data/catalog/knowledge_exclusions.json").read_text())

CONCERNS = {
    "여드름": ("여드름", "뾰루지", "화농", "면포"),
    "민감성": ("민감", "아토피", "자극감"),
    "붉어짐": ("붉어", "홍조"),
    "색소침착": ("미백", "색소", "기미", "주근깨", "칙칙"),
    "모공": ("모공",),
    "주름": ("주름",),
    "탄력": ("탄력", "처짐"),
    "건조": ("건조", "악건성"),
}


def concern_name(value):
    text = str(value or "미확인")
    return next((k for k, terms in CONCERNS.items() if any(t in text for t in terms)), text)


def dataset_root(kind):
    configured = settings.makeup_data_path if kind == "makeup" else settings.skincare_data_path
    if configured:
        return settings.resolved(Path(configured))
    needle = "문제성피부" if kind == "makeup" else "스킨케어"
    return next((p for p in ROOT.parent.iterdir() if p.is_dir() and needle in unicodedata.normalize("NFC", p.name)), None)


def jsonl_records(stream, origin):
    for line_no, line in enumerate(stream, 1):
        if not line.strip():
            continue
        try:
            data = json.loads(line.decode("utf-8-sig"))
            if isinstance(data, dict) and isinstance(data.get("info"), dict) and "answer" in data["info"]:
                yield f"{origin}:{line_no}", data, None
        except (ValueError, UnicodeError) as exc:
            yield f"{origin}:{line_no}", None, str(exc)


def raw_records(kind, root):
    paths = root.rglob("*.json") if kind == "makeup" else chain(root.rglob("*.jsonl"), root.rglob("*.zip"))
    for path in paths:
        if kind == "makeup":
            try:
                yield str(path), json.loads(path.read_text(encoding="utf-8-sig")), None
            except (ValueError, OSError) as exc:
                yield str(path), None, str(exc)
        elif path.suffix == ".jsonl":
            try:
                with path.open("rb") as stream:
                    yield from jsonl_records(stream, str(path))
            except OSError as exc:
                yield str(path), None, str(exc)
        else:
            try:
                with zipfile.ZipFile(path) as archive:
                    for entry in archive.namelist():
                        if not entry.endswith(".jsonl"):
                            continue
                        with archive.open(entry) as stream:
                            yield from jsonl_records(stream, f"{path}!{entry}")
            except (OSError, zipfile.BadZipFile) as exc:
                yield str(path), None, str(exc)


def normalize_record(kind, data, origin):
    if kind == "makeup":
        annotation = data.get("Annotation_info", {})
        human = data.get("Human_info", {})
        record_id = str(data.get("Data_info", {}).get("SEQ", ""))
        group = record_id.split("_")[0]
        question, answer = annotation.get("User Question", ""), annotation.get("Makeup Response", "")
        concern = human.get("Skin Problem Type", "")
        skin_type = data.get("Skin_info", {}).get("Skin condition category", "미확인")
        sources = [v for k, v in data.items() if k.startswith("Source_info") and any(v.get(f"Title{i}") for i in range(1, 6))]
        extra = {"makeup_purpose": human.get("makeup purpose", ""), "ingredient_terms": annotation.get("Recommended Ingredients", "")}
    else:
        info, meta = data["info"], data.get("meta", {})
        record_id = str(info.get("id", ""))
        group = str(info.get("source_survey_id", record_id))
        question, answer = info.get("question", ""), info.get("answer", "")
        concern, skin_type = info.get("target_concern", ""), meta.get("skin_type", "미확인")
        sources = info.get("evidence_sources", [])
        extra = {'ingredient_explanations': [
            {'section': step.get('step'), 'title': step['title'], 'text': step['content']}
            for step in data.get('chain_of_thought', [])
            if isinstance(step, dict) and isinstance(step.get('title'), str)
            and '성분' in step['title'] and isinstance(step.get('content'), str)
            and step['content'].strip()
        ]}
    if not record_id or not isinstance(question, str) or not isinstance(answer, str) or not question.strip() or not answer.strip():
        raise ValueError("필수 ID·질문·답변 누락")
    sources_text = json.dumps(sources, ensure_ascii=False)
    quality = "needs_review" if not sources or re.search(r"xxxx|PMID:12345678", sources_text, re.I) else "usable"
    exclusion = EXCLUSIONS.get(f"{kind}:{record_id}")
    if exclusion:
        quality = "needs_review"
        extra['quality_reason'] = exclusion['reason']
    fingerprint = hashlib.sha256(re.sub(r"\s+", "", answer).encode()).hexdigest()
    return {
        "record_id": f"{kind}:{record_id}", "dataset": kind, "source_group_id": f"{kind}:{group}",
        "concern": concern_name(concern), "original_concern": concern, "skin_type": skin_type,
        "question": question.strip(), "answer": answer.strip(), "sources": sources,
        "quality_status": quality, "content_hash": fingerprint, "origin": origin, **extra,
    }


def prepare(limit=0, reviewed_ids=None):
    out = settings.resolved(settings.processed_path)
    out.mkdir(parents=True, exist_ok=True)
    report = {"datasets": {}, "note": "usable은 형식 검사 통과 상태이며 외부 효능 검증 완료를 의미하지 않음"}
    seen_ids, seen_answers = set(), set()
    approved = set(json.loads(Path(reviewed_ids).read_text())) if reviewed_ids else set()
    with (out / "knowledge.jsonl").open("w") as knowledge, (out / "heldout.jsonl").open("w") as heldout, (out / "issues.jsonl").open("w") as issues:
        for kind in ("makeup", "skincare"):
            root = dataset_root(kind)
            if root is None:
                raise FileNotFoundError(f"{kind} 원본 경로를 .env에서 지정하세요.")
            count, concerns, quality = Counter(), Counter(), Counter()
            for origin, data, error in raw_records(kind, root):
                if limit and count["read"] >= limit:
                    break
                count["read"] += 1
                if kind == "makeup" and isinstance(data, dict) and ("Annotation_info" not in data or "Main Keywords" in data.get("Annotation_info", {})):
                    count["source_only"] += 1
                    continue
                try:
                    if error:
                        raise ValueError(error)
                    row = normalize_record(kind, data, origin)
                    if row["record_id"] in seen_ids or row["content_hash"] in seen_answers:
                        count["duplicate"] += 1
                        continue
                    seen_ids.add(row["record_id"])
                    seen_answers.add(row["content_hash"])
                    if row["record_id"] in approved and row["record_id"] not in EXCLUSIONS:
                        row["quality_status"] = "reviewed"
                    group_hash = int(hashlib.sha256(row["source_group_id"].encode()).hexdigest()[:8], 16)
                    split = "evaluation" if group_hash % 10 == 0 else "knowledge"
                    row["split"] = split
                    (heldout if split == "evaluation" else knowledge).write(json.dumps(row, ensure_ascii=False) + "\n")
                    count[split] += 1
                    concerns[row["concern"]] += 1
                    quality[row["quality_status"]] += 1
                    if row["quality_status"] == "needs_review" or str(row["original_concern"]) not in origin:
                        issues.write(json.dumps({"record_id": row["record_id"], "origin": origin, "concern": row["original_concern"], "quality": row["quality_status"]}, ensure_ascii=False) + "\n")
                except (ValueError, TypeError, KeyError, AttributeError) as exc:
                    count["failed"] += 1
                    issues.write(json.dumps({"origin": origin, "error": str(exc)}, ensure_ascii=False) + "\n")
            report["datasets"][kind] = {"root": str(root), "counts": dict(count), "concerns": dict(concerns), "quality": dict(quality)}
    reports = ROOT / "data/reports"
    reports.mkdir(parents=True, exist_ok=True)
    (reports / "audit.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=0, help="각 데이터에서 읽을 최대 기록 수, 0=전체")
    parser.add_argument("--reviewed-ids", help="직접 검수한 record_id의 JSON 배열")
    args = parser.parse_args()
    prepare(args.limit, args.reviewed_ids)
