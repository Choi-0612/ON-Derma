"""Prepare traceable makeup targets, retaining original-source group splits."""
import argparse
import hashlib
import json
from pathlib import Path

from backend.config import ROOT, settings
from backend.schemas import Guide, Profile
from ai.generate import validate_guide


def format_example(profile, guide, reference):
    return {"messages": [
        {"role": "system", "content": "문진과 검색 자료를 반영하여 한국어 메이크업 가이드 JSON을 작성한다. 사용자가 선택한 도구만 쓰고 근거 ID는 M1만 사용한다. 자료가 부분 발췌이면 근거가 있는 단계만 안내한다. 성분 근거가 없으면 성분 후보는 비워 둔다. 제품과 링크를 생성하지 않는다."},
        {"role": "user", "content": json.dumps({"profile": profile.model_dump(), "references": {'makeup': [{"record_id": 'M1', "answer": reference}], 'skincare': []}}, ensure_ascii=False)},
        {"role": "assistant", "content": guide.model_dump_json()},
    ]}


def prepare(reviewed_examples, output=None):
    examples = json.loads(reviewed_examples.read_text())
    approved = {example['record_id']: example for example in examples}
    if len(approved) != len(examples):
        raise ValueError('검수 사례의 record_id가 중복되었습니다.')
    output = output or ROOT / 'data/sft'
    count = {"train": 0, "valid": 0, "test": 0}
    files = {k: [] for k in count}
    sources = {k: [] for k in count}
    for line in (settings.resolved(settings.processed_path) / 'knowledge.jsonl').open():
        row = json.loads(line)
        if row['dataset'] != 'makeup' or row['record_id'] not in approved or row.get('split') != 'knowledge':
            continue
        example = approved.pop(row['record_id'])
        profile = Profile.model_validate(example['profile'])
        fragments = example.get('reference_excerpts', [example.get('reference_excerpt', row['answer'])])
        if not isinstance(fragments, list) or not fragments or any(not isinstance(part, str) or not part.strip() or part not in row['answer'] for part in fragments):
            raise ValueError('reference_excerpt는 해당 원문에서 그대로 발췌한 내용이어야 합니다.')
        reference = '\n'.join(fragments)
        selected_row = dict(row, answer=reference)
        guide = validate_guide(Guide.model_validate(example['guide']), {'makeup': [selected_row], 'skincare': []}, profile)
        for step in guide.makeup_steps:
            step.evidence_ids = ['M1']
        bucket = int(hashlib.sha256(row['source_group_id'].encode()).hexdigest()[:8], 16) % 10
        split = 'valid' if bucket == 1 else 'test' if bucket == 2 else 'train'
        files[split].append(json.dumps(format_example(profile, guide, reference), ensure_ascii=False))
        sources[split].append({'record_id': row['record_id'], 'source_group_id': row['source_group_id'], 'content_hash': row.get('content_hash'), 'review_kind': example.get('review_kind', 'explicit_review')})
        count[split] += 1
    if not all(count.values()):
        raise ValueError(f'검수한 원천 사례가 부족합니다: {count}. train/valid/test 모두에 사례가 필요합니다.')
    if approved:
        raise ValueError('검수 목록에 검색용 메이크업 사례가 아닌 ID가 있습니다. 평가용 사례는 학습할 수 없습니다.')
    output.mkdir(parents=True, exist_ok=True)
    for split, rows in files.items():
        (output / f'{split}.jsonl').write_text('\n'.join(rows) + '\n')
    manifest = {'reviewed_examples_sha256': hashlib.sha256(reviewed_examples.read_bytes()).hexdigest(), 'sources': sources, 'file_hashes': {split: hashlib.sha256((output / f'{split}.jsonl').read_bytes()).hexdigest() for split in files}}
    (output / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2))
    print(count)
    return count


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--reviewed-examples', required=True, type=Path)
    p.add_argument('--output', type=Path)
    args = p.parse_args()
    prepare(args.reviewed_examples, args.output)
