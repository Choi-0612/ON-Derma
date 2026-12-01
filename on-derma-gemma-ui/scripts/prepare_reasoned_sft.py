"""Replace formulaic rationale labels with checked, source-grounded base-model prose.

This is weak supervision, not expert validation. Failed rationale components are
omitted from supervision; useful makeup/care fields and source splits survive.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re

from ai.generate import repetitive_reason, validate_guide
from ai.guide_contract import UNSAFE, complete_partial, mismatched_skin_claim, role_names
from ai.ingredients import ALIASES, canonical, present_in_text
from backend.schemas import Guide, Profile


def task_for(split, profile, candidate):
    task = {'split': split, 'concern': profile.primary_concern, 'name': candidate['name'],
            'skin_type': profile.skin_type,
            'roles': sorted(candidate['roles']),
            'passages': sorted({p['text'] for p in candidate['supporting_passages']})}
    key = hashlib.sha256(json.dumps(task, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    return key, task


def check_reason(text, task):
    if not 30 <= len(text) <= 300 or UNSAFE.search(text) or repetitive_reason(text):
        raise ValueError('설명 길이·반복·과도한 효능 표현')
    if any(mark in text for mark in ('‘', '’', '“', '”', '"', "'", '{', '}', 'http')):
        raise ValueError('인용·JSON·링크 대신 짧은 설명이 필요합니다.')
    if mismatched_skin_claim(text, task.get('skin_type')):
        raise ValueError('사용자와 다른 피부 타입의 적합성 주장입니다.')
    if not present_in_text(task['name'], text) or task['concern'] not in text:
        raise ValueError('성분과 사용자 고민의 연결이 없습니다.')
    roles = set(role_names(text))
    if not roles or not roles <= set(task['roles']):
        raise ValueError('해당 성분 근거 밖의 역할이 있습니다.')
    if any(present_in_text(names[0], text) for key, names in ALIASES.items() if key != canonical(task['name'])):
        raise ValueError('다른 성분을 추가했습니다.')
    if any(word in text for word in ('자료는', '라고 설명', '연결해 설명', '자료에 제시된')):
        raise ValueError('정답 문장틀 대신 성분의 역할과 이유가 필요합니다.')
    body = text.rsplit(f" {task['concern']} 고민에서는", 1)[0]
    if task['concern'] == '색소침착' and re.search(r'모공|주름', body) and not re.search(r'색소침착|미백|멜라닌', body):
        raise ValueError('다른 고민의 역할 설명을 색소침착 이유로 옮겼습니다.')
    return text


def apply_reasons(example, tasks, cache, profile):
    example = json.loads(json.dumps(example))
    ctx = json.loads(example['messages'][1]['content'].split('\n', 1)[1])
    target = json.loads(example['messages'][-1]['content'])
    kept = []
    for candidate, key in zip(target.get('ingredient_candidates', []), tasks):
        if cache[key]['status'] == 'accepted':
            candidate['reason'] = cache[key]['reason']
            kept.append(candidate)
    if kept:
        target['ingredient_candidates'] = kept
    elif 'ingredient_candidates' in target:
        del target['ingredient_candidates']
        example['task_fields'].remove('ingredient_candidates')
        ctx['output_fields'].remove('ingredient_candidates')
        ctx['output_example'].pop('ingredient_candidates', None)
    prefix = example['messages'][1]['content'].split('\n', 1)[0]
    example['messages'][1]['content'] = prefix + '\n' + json.dumps(ctx, ensure_ascii=False)
    guide = Guide.model_validate(complete_partial(target, example['task_fields']))
    validate_guide(guide, ctx['references'], profile)
    example['messages'][-1]['content'] = json.dumps(target, ensure_ascii=False, separators=(',', ':'))
    return example


def prepare(source, output, limit=None):
    from ai.local_model import LocalModel, SAMPLING
    from backend.config import settings
    from transformers import AutoTokenizer

    output.mkdir(parents=True, exist_ok=True)
    cache_path, progress_path = output / 'reason-cache.jsonl', output / 'progress.json'
    manifest = json.loads((source / 'manifest.json').read_text())
    lineage = {r['record_id']: r for r in map(json.loads, (source / 'lineage.jsonl').read_text().splitlines())}
    examples, tasks = {}, {}
    for split in ('train', 'valid', 'test'):
        rows = [json.loads(line) for line in (source / f'{split}.jsonl').read_text().splitlines()]
        assert hashlib.sha256((source / f'{split}.jsonl').read_bytes()).hexdigest() == manifest['file_hashes'][split]
        examples[split] = []
        for row, origin in zip(rows, manifest['sources'][split], strict=True):
            profile = Profile.model_validate(lineage[origin['record_id']]['profile'])
            ctx = json.loads(row['messages'][1]['content'].split('\n', 1)[1])
            keys = []
            for candidate in ctx['allowed_ingredients']:
                key, task = task_for(split, profile, candidate)
                tasks[key] = task
                keys.append(key)
            examples[split].append((row, profile, keys))
    cache = {r['key']: r for r in map(json.loads, cache_path.read_text().splitlines())} if cache_path.exists() else {}
    pending = [key for key in tasks if key not in cache]
    # Start with distinct concern/ingredient combinations for the inspectable probe.
    first, rest, seen = [], [], set()
    for key in pending:
        group = tasks[key]['concern'], tasks[key]['name']
        (rest if group in seen else first).append(key)
        seen.add(group)
    pending = first + rest
    state = {'pid': __import__('os').getpid(), 'phase': 'reason_preparation', 'status': 'running',
             'unique_tasks': len(tasks), 'cached': len(cache), 'source': str(source), 'output': str(output),
             'sampling': SAMPLING, 'label_origin': 'local_base_model_grounded_prose_not_expert_review'}

    def update(**values):
        state.update(values, updated_at=datetime.now(timezone.utc).isoformat())
        progress_path.write_text(json.dumps(state, ensure_ascii=False, indent=2))

    update()
    if pending:
        settings.adapter_path = ''
        model = LocalModel()
        with cache_path.open('a') as stream:
            for key in pending[:limit] if limit is not None else pending:
                task = tasks[key]
                messages = [{'role': 'system', 'content': '스킨케어 성분을 선택한 이유를 한국어 1~2문장으로 설명한다. 성분 이름과 피부 고민을 명시하고, 주어진 구절의 실제 역할만 자연스럽게 풀어 쓴다. 인용문·JSON·목록·자료 소개·다른 성분·치료 효과는 쓰지 않는다. 가격이나 제품을 추천하지 않는다.'},
                            {'role': 'user', 'content': json.dumps({k: v for k, v in task.items() if k != 'split'}, ensure_ascii=False)}]
                item = {'key': key, 'task': task, 'status': 'rejected', 'attempts': []}
                for seed in (42, 43):
                    text = model.generate(messages, max_tokens=160, seed=seed).strip()
                    attempt = {'seed': seed, 'raw': text}
                    try:
                        item.update(status='accepted', reason=check_reason(text, task))
                    except ValueError as exc:
                        attempt['error'] = str(exc)
                    item['attempts'].append(attempt)
                    if item['status'] == 'accepted':
                        break
                stream.write(json.dumps(item, ensure_ascii=False) + '\n');stream.flush()
                cache[key] = item
                update(cached=len(cache), accepted=sum(r['status'] == 'accepted' for r in cache.values()), last_key=key)
                print(len(cache), '/', len(tasks), item['status'], task['concern'], task['name'], flush=True)
        del model
    if any(key not in cache for key in tasks):
        update(status='probe_complete', remaining=sum(key not in cache for key in tasks))
        return
    tokenizer = AutoTokenizer.from_pretrained(settings.model_path)
    output_rows, counts = {}, Counter()
    for split, rows in examples.items():
        output_rows[split] = []
        for row, profile, keys in rows:
            result = apply_reasons(row, keys, cache, profile)
            assert len(tokenizer.apply_chat_template(result['messages'], return_dict=False)) <= 2560
            output_rows[split].append(result)
            counts['examples'] += 1
            counts['retained_ingredient_candidates'] += len(json.loads(result['messages'][-1]['content']).get('ingredient_candidates', []))
            counts['partial_ingredient_field_omitted'] += 'ingredient_candidates' in row['task_fields'] and 'ingredient_candidates' not in result['task_fields']
    for split in output_rows:
        path = output / f'{split}.jsonl'
        if path.exists():
            raise ValueError('기존 학습 파일을 덮어쓰지 않습니다.')
    for split, rows in output_rows.items():
        (output / f'{split}.jsonl').write_text('\n'.join(json.dumps(row, ensure_ascii=False) for row in rows) + '\n')
    manifest['file_hashes'] = {split: hashlib.sha256((output / f'{split}.jsonl').read_bytes()).hexdigest() for split in output_rows}
    manifest['rationale_labels'] = 'source-grounded local base-model prose; partial supervision; not expert review'
    (output / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2))
    (output / 'lineage.jsonl').write_bytes((source / 'lineage.jsonl').read_bytes())
    report = {'counts': dict(counts), 'splits': {s: len(r) for s, r in output_rows.items()}, 'unique_reason_tasks': len(tasks), 'accepted_reason_tasks': sum(cache[k]['status'] == 'accepted' for k in tasks), 'source_report': json.loads((source / 'report.json').read_text())}
    (output / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2))
    update(status='completed', phase='dataset_ready', report=report)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--limit', type=int, help='검토용으로 새 설명 작업 N개만 실행; 생략하면 전체')
    args = parser.parse_args()
    prepare(args.source, args.output, args.limit)
