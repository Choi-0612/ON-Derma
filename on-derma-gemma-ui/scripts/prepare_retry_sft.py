"""Add masked correction dialogues without replacing original source examples."""
import argparse
from collections import Counter
import copy
import hashlib
import json
from pathlib import Path

from ai.generate import method_origins, retry_request, validate_guide
from ai.guide_contract import GuidePrompt, build_prompt, complete_partial
from backend.config import ROOT
from backend.schemas import Guide, Profile


def repair_example(example, profile, kind):
    context = json.loads(example['messages'][1]['content'].split('\n', 1)[1])
    target = json.loads(example['messages'][-1]['content'])
    bad = copy.deepcopy(target)
    refs = context['references']
    if kind == 'citation':
        for step in bad['makeup_steps']:
            origins = method_origins(step['method'], refs['makeup'])
            wrong = next((r['record_id'] for r in refs['makeup']
                          if r['record_id'] not in origins and r['record_id'] not in step['evidence_ids']), 'M999')
            if wrong not in step['evidence_ids']:
                step['evidence_ids'] = [wrong]
                break
        else:
            return None
    elif kind in ('unknown_ingredient', 'duplicate_ingredient'):
        if not bad.get('ingredient_candidates'):
            return None
        candidate = copy.deepcopy(bad['ingredient_candidates'][0])
        if kind == 'unknown_ingredient':
            number = int(hashlib.sha256(example['messages'][1]['content'].encode()).hexdigest()[:8], 16)
            candidate['name'] = ('비타민 C', '비타민 B5', '아줄렌')[number % 3]
        bad['ingredient_candidates'].append(candidate)
    else:
        raise ValueError(f'Unknown corruption: {kind}')
    guide = Guide.model_validate(complete_partial(bad, example['task_fields']))
    try:
        validate_guide(guide, refs, profile)
    except ValueError as error:
        prompt = GuidePrompt(example['messages'][:2], refs,
                             {r['record_id']: r['record_id'] for rows in refs.values() for r in rows},
                             context['allowed_ingredients'], build_prompt(profile, refs).tool_rule,
                             example['messages'][1]['content'].split('\n', 1)[0], example['task_fields'])
        note, _, _ = retry_request(prompt, profile, guide, error)
        result = copy.deepcopy(example)
        result['messages'] = [*example['messages'][:-1],
                              {'role': 'assistant', 'content': json.dumps(bad, ensure_ascii=False, separators=(',', ':'))},
                              {'role': 'user', 'content': note}, example['messages'][-1]]
        return result
    return None


def prepare(source, output, tokenizer, max_length=2560):
    if output.exists():
        raise ValueError('기존 학습 자료를 덮어쓰지 않습니다.')
    manifest = json.loads((source / 'manifest.json').read_text())
    lineage = {r['record_id']: r for r in map(json.loads, (source / 'lineage.jsonl').read_text().splitlines())}
    counts, lengths, files, sources = Counter(), [], {}, {}
    kinds = ('citation', 'unknown_ingredient', 'duplicate_ingredient')
    for split in ('train', 'valid', 'test'):
        path = source / f'{split}.jsonl'
        assert hashlib.sha256(path.read_bytes()).hexdigest() == manifest['file_hashes'][split]
        files[split], sources[split] = [], []
        for line, origin in zip(path.read_text().splitlines(), manifest['sources'][split], strict=True):
            example = json.loads(line)
            profile = Profile.model_validate(lineage[origin['record_id']]['profile'])
            files[split].append(line)
            sources[split].append(origin)
            counts['originals'] += 1
            lengths.append(len(tokenizer.apply_chat_template(example['messages'], return_dict=False)))
            number = int(hashlib.sha256(origin['record_id'].encode()).hexdigest()[:8], 16)
            if number % 2:
                continue
            kind = kinds[(number // 2) % len(kinds)]
            variant = repair_example(example, profile, kind)
            if variant is None:
                counts['inapplicable_variant'] += 1
                continue
            tokens = len(tokenizer.apply_chat_template(variant['messages'], return_dict=False))
            if tokens > max_length:
                counts['variant_over_length_original_retained'] += 1
                continue
            files[split].append(json.dumps(variant, ensure_ascii=False))
            sources[split].append(dict(origin, augmentation='retry_' + kind))
            lengths.append(tokens)
            counts[kind] += 1
    output.mkdir(parents=True)
    for split, lines in files.items():
        (output / f'{split}.jsonl').write_text('\n'.join(lines) + '\n')
    manifest['sources'] = sources
    manifest['file_hashes'] = {s: hashlib.sha256((output / f'{s}.jsonl').read_bytes()).hexdigest() for s in files}
    manifest['generation_sha256'] = hashlib.sha256((ROOT / 'ai/generate.py').read_bytes()).hexdigest()
    manifest['retry_contract'] = 'ai.generate.retry_request'
    manifest['augmentation_sha256'] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    manifest['parent_manifest_sha256'] = hashlib.sha256((source / 'manifest.json').read_bytes()).hexdigest()
    manifest['augmentation'] = 'Invalid history is prompt-masked; only the original correct final answer is supervised.'
    (output / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2))
    (output / 'lineage.jsonl').write_bytes((source / 'lineage.jsonl').read_bytes())
    report = {'counts': dict(counts), 'splits': {s: len(rows) for s, rows in files.items()},
              'max_tokens': max(lengths), 'original_source_examples': len(lineage),
              'repair_variants_are_not_new_independent_sources': True,
              'supervision': 'mask_prompt=true trains the last assistant only; bad history is not a target'}
    (output / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    from transformers import AutoTokenizer
    from backend.config import settings
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    prepare(args.source, args.output, AutoTokenizer.from_pretrained(settings.model_path))
