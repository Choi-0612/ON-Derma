"""Keep original role explanations instead of inventing synthetic mechanisms."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
from ai.guide_contract import source_rationale
from backend.schemas import Profile
from scripts.prepare_reasoned_sft import apply_reasons, check_reason, task_for


def source_reason(task):
    choices = [task['passages'], *[[p] for p in task['passages']]]
    for passages in choices:
        reason = source_rationale(task['name'], task['concern'], passages, task.get('skin_type'))
        if not reason:
            continue
        try:
            return check_reason(reason, task)
        except ValueError:
            pass
    return None


def prepare(source, output, max_length=2560):
    from backend.config import settings
    from transformers import AutoTokenizer

    if any((output / f'{s}.jsonl').exists() for s in ('train', 'valid', 'test')):
        raise ValueError('기존 학습 자료를 덮어쓰지 않습니다.')
    tokenizer = AutoTokenizer.from_pretrained(settings.model_path)
    manifest = json.loads((source / 'manifest.json').read_text())
    lineage = {r['record_id']: r for r in map(json.loads, (source / 'lineage.jsonl').read_text().splitlines())}
    files, cache, counts = {}, {}, Counter()
    lengths = []
    for split in ('train', 'valid', 'test'):
        path = source / f'{split}.jsonl'
        assert hashlib.sha256(path.read_bytes()).hexdigest() == manifest['file_hashes'][split]
        files[split] = []
        for line, origin in zip(path.read_text().splitlines(), manifest['sources'][split], strict=True):
            example = json.loads(line)
            profile = Profile.model_validate(lineage[origin['record_id']]['profile'])
            ctx = json.loads(example['messages'][1]['content'].split('\n', 1)[1])
            keys = []
            for candidate in ctx['allowed_ingredients']:
                key, task = task_for(split, profile, candidate)
                if key not in cache:
                    reason = source_reason(task)
                    cache[key] = {'key': key, 'task': task, 'status': 'accepted' if reason else 'rejected', 'reason': reason}
                keys.append(key)
            selected = {key: dict(cache[key]) for key in keys}
            result = apply_reasons(example, keys, selected, profile)
            tokens = len(tokenizer.apply_chat_template(result['messages'], return_dict=False))
            # Remove only the longest rationale component if it exceeds the window.
            while tokens > max_length:
                kept = [key for key in keys if selected[key]['status'] == 'accepted']
                if not kept:
                    raise ValueError('성분 설명을 제외해도 길이를 초과합니다. 원본의 유용한 부분을 다시 나누세요.')
                key = max(kept, key=lambda k: len(selected[k]['reason']))
                selected[key]['status'] = 'rejected'
                counts['ingredient_omitted_for_length'] += 1
                result = apply_reasons(example, keys, selected, profile)
                tokens = len(tokenizer.apply_chat_template(result['messages'], return_dict=False))
            target = json.loads(result['messages'][-1]['content'])
            counts['examples'] += 1
            counts['ingredient_candidates'] += len(target.get('ingredient_candidates', []))
            counts['examples_with_ingredients'] += bool(target.get('ingredient_candidates'))
            counts['ingredient_field_omitted'] += 'ingredient_candidates' in example['task_fields'] and 'ingredient_candidates' not in result['task_fields']
            lengths.append(tokens)
            files[split].append(json.dumps(result, ensure_ascii=False))
    output.mkdir(parents=True, exist_ok=True)
    for split, lines in files.items():
        (output / f'{split}.jsonl').write_text('\n'.join(lines) + '\n')
    manifest['file_hashes'] = {s: hashlib.sha256((output / f'{s}.jsonl').read_bytes()).hexdigest() for s in files}
    manifest['rationale_labels'] = 'original single-ingredient role passage with concern context; no generated mechanisms; not expert review'
    (output / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2))
    (output / 'lineage.jsonl').write_bytes((source / 'lineage.jsonl').read_bytes())
    (output / 'rationale-audit.jsonl').write_text('\n'.join(json.dumps(r, ensure_ascii=False) for r in cache.values()) + '\n')
    report = {'counts': dict(counts), 'splits': {s: len(r) for s, r in files.items()},
              'max_tokens': max(lengths), 'unique_rationales': len(cache),
              'accepted_rationales': sum(r['status'] == 'accepted' for r in cache.values()),
              'source_report': json.loads((source / 'report.json').read_text())}
    (output / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    prepare(args.source, args.output)
