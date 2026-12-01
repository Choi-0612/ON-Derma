"""Salvage source-backed application steps; never treat rule filtering as expert review."""
import argparse
from collections import Counter
import hashlib
import json
import re
from pathlib import Path

from ai.generate import profile_summary, validate_guide
from ai.tools import mentions_tool
from backend.config import ROOT, settings
from backend.schemas import Guide, Profile, Step
from scripts.data import EXCLUSIONS
from scripts.prepare_sft import format_example, prepare

from ai.source_parts import TOOLS, PRODUCT, fragments, selected_method


def build_example(row, parts, tokenizer, max_length, rejected):
    question = row['question']
    tools = [tool for tool in TOOLS if mentions_tool(question, tool)]
    if not tools:
        tools = [tool for tool in TOOLS if any(mentions_tool(part, tool) for part in parts)]
    if not tools:
        rejected['no_tool_evidence'] += 1
        return None
    selected = [(part, selected_method(part, tools)) for part in parts]
    selected = [(part, method) for part, method in selected if method]
    # Keep all usable fragments in the audit pool, but bound each training conversation.
    selected = selected[:4]
    if not selected or not any(PRODUCT.search(method) for _, method in selected) or not any(mentions_tool(method, tool) for _, method in selected for tool in tools):
        rejected['no_selected_tool_action'] += 1
        return None
    concern = re.sub(r'\s+', '', row['concern'])
    concern = {'노화피부': '주름', '주사피부': '붉어짐', '모세혈관확장피부': '붉어짐'}.get(concern, concern)
    discomfort = re.split(r'[.!?。]\s*', question.rstrip('.!?。'))[-1].strip()[-400:] or f'{concern} 부위 메이크업'
    purpose = '수정 화장' if '수정' in discomfort else '커버' if re.search(r'커버|컨실러|색보정', discomfort) else '자연스러운 베이스'
    profile = Profile(concerns=[concern], primary_concern=concern, makeup_discomfort=discomfort, skin_type={'정상': '중성'}.get(row['skin_type'], row['skin_type']) or '모름', makeup_purpose=purpose, tools=tools)
    while selected:
        if not any(PRODUCT.search(method) for _, method in selected) or not any(mentions_tool(method, tool) for _, method in selected for tool in tools):
            break
        steps = [Step(title=(PRODUCT.search(method).group() + ' 사용' if PRODUCT.search(method) else '바르는 방법'), method=method, evidence_ids=[row['record_id']]) for _, method in selected]
        guide = Guide(profile_summary=profile_summary(profile), makeup_steps=steps, care_goals=[], ingredient_candidates=[], limitations=[])
        guide = validate_guide(guide, {'makeup': [row], 'skincare': []}, profile)
        for step in guide.makeup_steps:
            step.evidence_ids = ['M1']
        reference = '\n'.join(part for part, _ in selected)
        length = len(tokenizer.apply_chat_template(format_example(profile, guide, reference)['messages'], return_dict=False))
        if length <= max_length:
            return {'record_id': row['record_id'], 'review_kind': 'rule_filtered_partial_source_not_expert_review', 'profile': profile.model_dump(), 'reference_excerpts': [part for part, _ in selected], 'guide': {**guide.model_dump(), 'makeup_steps': [{**step.model_dump(), 'evidence_ids': [row['record_id']]} for step in guide.makeup_steps]}, 'tokens': length}
        selected.pop()
        rejected['length_fragment_removed'] += 1
    rejected['no_fitting_tool_action'] += 1
    return None


def build(output, model, max_length):
    from transformers import AutoTokenizer
    tokenizer = AutoTokenizer.from_pretrained(model)
    examples, pool, seen = [], [], set()
    rejected, concerns, tools = Counter(), Counter(), Counter()
    scanned, groups = 0, set()
    for line in (settings.resolved(settings.processed_path) / 'knowledge.jsonl').open():
        row = json.loads(line)
        if row['dataset'] != 'makeup':
            continue
        scanned += 1
        if row.get('split') != 'knowledge' or row['record_id'] in EXCLUSIONS or row.get('quality_status') == 'excluded':
            rejected['heldout_or_excluded_record'] += 1
            continue
        parts = fragments(row['answer'], rejected)
        if not parts:
            rejected['no_usable_fragment'] += 1
            continue
        pool.append({'record_id': row['record_id'], 'source_group_id': row['source_group_id'], 'fragments': parts})
        example = build_example(row, parts, tokenizer, max_length, rejected)
        if example is None:
            continue
        # Same wording/profile must not inflate counts or cross an evaluation boundary.
        fingerprint = hashlib.sha256(json.dumps({'concern': example['profile']['primary_concern'], 'skin_type': example['profile']['skin_type'], 'tools': example['profile']['tools'], 'methods': [step['method'] for step in example['guide']['makeup_steps']]}, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
        if fingerprint in seen:
            rejected['duplicate_target'] += 1
            continue
        seen.add(fingerprint)
        examples.append(example)
        groups.add(row['source_group_id'])
        concerns.update(example['profile']['concerns'])
        tools.update(example['profile']['tools'])
    output.mkdir(parents=True, exist_ok=True)
    source = output / 'filtered-examples.json'
    source.write_text(json.dumps(examples, ensure_ascii=False, indent=2))
    (output / 'fragment-pool.jsonl').write_text('\n'.join(json.dumps(row, ensure_ascii=False) for row in pool) + '\n')
    counts = prepare(source, output / 'sft')
    report = {'method': 'sentence/clause extraction and explicit tool alternative selection; no expert clinical validation', 'makeup_records_scanned': scanned, 'records_with_fragments': len(pool), 'usable_fragments': sum(len(row['fragments']) for row in pool), 'examples': len(examples), 'source_groups': len(groups), 'splits': counts, 'concerns': dict(concerns), 'tools': dict(tools), 'max_tokens': max(row['tokens'] for row in examples), 'rejections': dict(rejected), 'raw_data_modified': False}
    (output / 'extraction-report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, default=ROOT / 'data/training/lora-fragments-2026-10-17')
    parser.add_argument('--model', default='mlx-community/Qwen3-4B-4bit')
    parser.add_argument('--max-length', type=int, default=1024)
    args = parser.parse_args()
    build(args.output, args.model, args.max_length)
