"""Link useful makeup parts to skincare role evidence using the service contract."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
import re
from pathlib import Path

from ai.generate import profile_summary, validate_guide
from ai.guide_contract import build_prompt, skincare_parts
from ai.source_parts import PRODUCT, clean_question, fragments, method_score, method_title, requested_products, rewrite_method, selected_method
from ai.tools import mentions_tool
from backend.config import ROOT, settings
from backend.schemas import Guide, Profile
from scripts.data import EXCLUSIONS


def split_for(group):
    bucket = int(hashlib.sha256(group.encode()).hexdigest()[:8], 16) % 10
    return 'valid' if bucket == 1 else 'test' if bucket == 2 else 'train'


def concern_key(value):
    value = re.sub(r'\s+', '', value)
    return {'노화피부': '주름', '주사피부': '붉어짐', '모세혈관확장피부': '붉어짐'}.get(value, value)


def source_profile(row):
    tools = [tool for tool in ('손', '퍼프', '브러시') if mentions_tool(row['question'], tool)]
    if not tools:
        tools = [tool for tool in ('손', '퍼프', '브러시') if mentions_tool(row['answer'], tool)]
    if not tools:
        return None
    concern = concern_key(row['concern'])
    question = ' '.join(re.split(r'(?<=[.!?。])\s+', clean_question(row['question']))[-2:])[-400:]
    return Profile(concerns=[concern], primary_concern=concern, skin_type={'정상': '중성'}.get(row['skin_type'], row['skin_type']) or '모름', makeup_discomfort=question or f'{concern} 부위 화장', makeup_purpose=row.get('makeup_purpose') or '데일리', tools=tools)


def partial_profile(row, tool_pool):
    """Make a traceable subquestion for a useful instruction, not a new answer."""
    key = (split_for(row['source_group_id']), concern_key(row['concern']))
    for part in fragments(row['answer'], Counter()):
        product = PRODUCT.search(part)
        if not product:
            continue
        for tool in ('손', '퍼프', '브러시'):
            if not selected_method(part, [tool]):
                continue
            direct = mentions_tool(part, tool)
            support = any(source['source_group_id'] != row['source_group_id'] for source in tool_pool[(*key, tool, product.group().casefold())])
            if direct or support:
                concern = concern_key(row['concern'])
                return Profile(concerns=[concern], primary_concern=concern,
                    skin_type={'정상': '중성'}.get(row['skin_type'], row['skin_type']) or '모름',
                    makeup_discomfort=f'{product.group()} 사용법을 알려주세요. {tool}로 메이크업합니다.',
                    makeup_purpose=row.get('makeup_purpose') or '데일리', tools=[tool])
    return None


def target_for(profile, prompt, original_id):
    own = next((row for row in prompt.refs['makeup'] if row['record_id'] == original_id), None)
    if own is None:
        return None
    parts = [selected_method(part, profile.tools) for part in fragments(own['answer'], Counter())]
    parts = [part for part in parts if part]
    anchor = next((i for i, part in enumerate(parts) if any(mentions_tool(part, tool) for tool in profile.tools)), None)
    if not parts or not any(PRODUCT.search(part) for part in parts):
        return None
    indices = sorted(range(len(parts)), key=lambda i: (-method_score(parts[i], profile.makeup_discomfort), i))[:3]
    if anchor is not None and anchor not in indices:
        indices[-1] = anchor
    indices.sort()
    steps = [{'title': method_title(parts[i]), 'method': rewrite_method(parts[i]), 'evidence_ids': [original_id]} for i in indices]
    if anchor is None:
        products = {name.casefold() for part in parts for name in PRODUCT.findall(part)}
        supplement = None
        for other in prompt.refs['makeup']:
            if other['record_id'] == original_id:
                continue
            for part in fragments(other['answer'], Counter()):
                method = selected_method(part, profile.tools)
                if method and any(mentions_tool(method, tool) for tool in profile.tools) and products.intersection(name.casefold() for name in PRODUCT.findall(method)):
                    supplement = {'title': method_title(method), 'method': rewrite_method(method), 'evidence_ids': [other['record_id']]}
                    break
            if supplement:
                break
        if supplement is None:
            return None
        steps.append(supplement)
    candidates, goals = [], []
    for allowed in prompt.allowed:
        evidence_ids = [key for key, value in prompt.reference_keys.items() if value in allowed['evidence_ids']]
        goals.extend(allowed['roles'])
        roles = '·'.join(allowed['roles'])
        # This is an intermediate draft. prepare_reasoned_sft replaces these
        # factual labels with checked prose before the new training run.
        reason = f"{allowed['name']} 성분은 {profile.primary_concern} 관리에서 {roles} 역할을 고려할 수 있어요."
        if re.search(r'들떠|들뜨|들뜸', profile.makeup_discomfort) and '보습' in roles:
            reason += ' 들뜸을 고민한 문진에서는 메이크업 방법과 함께 보습 관리 방향을 확인할 수 있습니다.'
        elif re.search(r'번들|유분', profile.makeup_discomfort) and '피지' in roles:
            reason += ' 번들거림을 고민한 문진과 근거의 피지 조절 역할을 연결했습니다.'
        candidates.append({'name': allowed['name'], 'reason': reason, 'evidence_ids': evidence_ids})
    if not goals:
        goals = [goal for source in prompt.refs['skincare'] for goal in source['care_roles']]
    payload = {'profile_summary': profile_summary(profile), 'makeup_steps': steps, 'care_goals': list(dict.fromkeys(goals))[:2], 'ingredient_candidates': candidates, 'limitations': []}
    guide = validate_guide(Guide.model_validate(payload), prompt.refs, profile)
    result = {field: guide.model_dump()[field] for field in prompt.fields}
    for item in [*result['makeup_steps'], *result.get('ingredient_candidates', [])]:
        item['evidence_ids'] = [prompt.reference_keys[key] for key in item['evidence_ids']]
    return result


def build(output, model, max_length):
    if any((output / f'{split}.jsonl').exists() for split in ('train', 'valid', 'test')):
        raise ValueError('기존 학습 자료를 덮어쓰지 않습니다. 새 출력 경로를 지정하세요.')
    from transformers import AutoTokenizer
    tokenizer = AutoTokenizer.from_pretrained(model)
    rows = [json.loads(line) for line in (settings.resolved(settings.processed_path) / 'knowledge.jsonl').open()]
    eligible = [row for row in rows if row.get('split') == 'knowledge' and row['quality_status'] in ('usable', 'reviewed') and row['record_id'] not in EXCLUSIONS]
    makeup = [row for row in eligible if row['dataset'] == 'makeup']
    skin_pool, known_pool, makeup_pool, tool_pool = defaultdict(list), defaultdict(list), defaultdict(list), defaultdict(list)
    for row in eligible:
        key = (split_for(row['source_group_id']), concern_key(row['concern']))
        if row['dataset'] == 'skincare':
            parts = skincare_parts(row)
            if parts['ingredients'] or parts['passages']:
                skin_pool[key].append(row)
            if parts['ingredients']:
                known_pool[key].append(row)
        elif row['dataset'] == 'makeup':
            makeup_pool[key].append(row)
            for part in fragments(row['answer'], Counter()):
                for tool in ('손', '퍼프', '브러시'):
                    if mentions_tool(part, tool):
                        for product in sorted(set(PRODUCT.findall(part))):
                            tool_pool[(*key, tool, product.casefold())].append(row)
    files = {name: [] for name in ('train', 'valid', 'test')}
    sources = {name: [] for name in files}
    stats, reasons, purposes, skin_counts = Counter(), Counter(), Counter(), Counter()
    seen = set()
    trace = []
    for row in makeup:
        profile = source_profile(row)
        origin = 'source_question'
        usable = [selected_method(part, profile.tools) for part in fragments(row['answer'], Counter())] if profile else []
        usable = [part for part in usable if part and PRODUCT.search(part)]
        wanted = requested_products(profile.makeup_discomfort) if profile else set()
        if not usable or wanted and not any(wanted.intersection(requested_products(part)) for part in usable):
            profile = partial_profile(row, tool_pool)
            origin = 'supported_partial_instruction'
        if profile is None:
            reasons['no_tool_profile'] += 1; continue
        source_question_profile = profile.model_copy(deep=True)
        split = split_for(row['source_group_id']); key = (split, concern_key(row['concern']))
        number = int(hashlib.sha256(row['record_id'].encode()).hexdigest()[:8], 16)
        service_question = False
        # Include the short problem descriptions used by the actual chat, when
        # the source itself discusses that problem. Keep the source question too.
        if number % 3 == 0:
            for trigger, question in ((r'들떠|들뜨|들뜸', '화장이 들떠요'), (r'번들|유분', '금방 번들거려요'), (r'커버|가리', '자연스럽게 가리고 싶어요')):
                if re.search(trigger, row['answer']):
                    profile.makeup_discomfort = question
                    service_question = True
                    break
        candidates = (known_pool[key] if number % 3 and known_pool[key] else skin_pool[key])
        broad_candidates = candidates
        same_skin = [source for source in candidates if source['skin_type'] == profile.skin_type]
        candidates = same_skin or candidates
        skin_count = (0, 1, 2, 2, 2, 2)[number % 6]
        skincare = [candidates[number % len(candidates)]] if candidates and skin_count else []
        if skincare and skin_count == 2:
            first_names = {item['name'] for item in skincare_parts(skincare[0])['ingredients']}
            others = [source for source in broad_candidates if source['record_id'] != skincare[0]['record_id']]
            if number % 2 == 0:
                shared = [source for source in others if first_names.intersection(item['name'] for item in skincare_parts(source)['ingredients'])]
                others = shared or others
            if others:
                skincare.append(others[number % len(others)])
            if number % 2:
                skincare.reverse()
        refs = {'makeup': [row], 'skincare': skincare}
        own_parts = [selected_method(part, profile.tools) for part in fragments(row['answer'], Counter())]
        own_parts = [part for part in own_parts if part]
        anchors = []
        if not any(mentions_tool(part, tool) for part in own_parts for tool in profile.tools):
            for product in sorted({name.casefold() for part in own_parts for name in PRODUCT.findall(part)}):
                for tool in profile.tools:
                    anchors.extend(source for source in tool_pool[(*key, tool, product)] if source['source_group_id'] != row['source_group_id'])
            same_skin_anchor = [source for source in anchors if source['skin_type'] == row['skin_type']]
            anchors = same_skin_anchor or anchors
        if anchors:
            refs['makeup'].append(anchors[number % len(anchors)])
        distractors = [source for source in makeup_pool[key] if source['source_group_id'] != row['source_group_id']]
        if not anchors and distractors and number % 2:
            refs['makeup'].append(distractors[number % len(distractors)])
            if number % 4 == 1:
                refs['makeup'].reverse()
        prompt = build_prompt(profile, refs)
        if service_question and not any(source['record_id'] == row['record_id'] for source in prompt.refs['makeup']):
            profile = source_question_profile
            service_question = False
            reasons['service_question_reverted_to_source'] += 1
            prompt = build_prompt(profile, refs)
        if not any(source['record_id'] == row['record_id'] for source in prompt.refs['makeup']):
            partial = partial_profile(row, tool_pool)
            if partial is not None:
                profile = partial
                origin = 'supported_partial_instruction'
                service_question = False
                reasons['source_question_replaced_with_supported_partial'] += 1
                anchors = [source for part in fragments(row['answer'], Counter())
                           if selected_method(part, profile.tools)
                           for product in PRODUCT.findall(part) for tool in profile.tools
                           for source in tool_pool[(*key, tool, product.casefold())]
                           if source['source_group_id'] != row['source_group_id']]
                if anchors:
                    refs['makeup'] = [row, anchors[number % len(anchors)]]
                prompt = build_prompt(profile, refs)
        try:
            target = target_for(profile, prompt, row['record_id'])
        except ValueError as exc:
            reasons['target_validation'] += 1
            reasons['validation:' + str(exc)] += 1
            continue
        if target is None:
            reasons['no_supported_selected_tool_action'] += 1; continue
        messages = prompt.messages + [{'role': 'assistant', 'content': json.dumps(target, ensure_ascii=False, separators=(',', ':'))}]
        length = len(tokenizer.apply_chat_template(messages, return_dict=False))
        # Keep complete targets and matched evidence; remove only the distractor if needed.
        if length > max_length and len(refs['makeup']) > 1 and not anchors:
            refs['makeup'] = [row]
            prompt = build_prompt(profile, {'makeup': [row], 'skincare': skincare})
            target = target_for(profile, prompt, row['record_id'])
            if target is None:
                reasons['over_length_without_safe_tool_reduction'] += 1
                continue
            messages = prompt.messages + [{'role': 'assistant', 'content': json.dumps(target, ensure_ascii=False, separators=(',', ':'))}]
            length = len(tokenizer.apply_chat_template(messages, return_dict=False))
            reasons['distractor_removed_for_length'] += 1
        while length > max_length and skincare:
            # Keep the useful makeup case when detailed skincare exceeds context.
            skincare = skincare[:-1]
            prompt = build_prompt(profile, {'makeup': refs['makeup'], 'skincare': skincare})
            target = target_for(profile, prompt, row['record_id'])
            messages = prompt.messages + [{'role': 'assistant', 'content': json.dumps(target, ensure_ascii=False, separators=(',', ':'))}]
            length = len(tokenizer.apply_chat_template(messages, return_dict=False))
            reasons['skincare_reference_removed_for_length'] += 1
        if length > max_length:
            reasons['over_length'] += 1; continue
        fingerprint = hashlib.sha256(json.dumps(messages, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
        if fingerprint in seen:
            reasons['duplicate'] += 1; continue
        seen.add(fingerprint)
        files[split].append(json.dumps({'messages': messages, 'task_fields': prompt.fields}, ensure_ascii=False))
        support = [source for group in prompt.refs.values() for source in group if source['record_id'] != row['record_id']]
        sources[split].append({'record_id': row['record_id'], 'source_group_id': row['source_group_id'], 'support_groups': sorted({source['source_group_id'] for source in support}), 'support_ids': [source['record_id'] for source in support], 'content_hash': row['content_hash'], 'review_kind': 'rule_filtered_linked_sources_not_expert_review'})
        trace.append({'record_id': row['record_id'], 'profile': profile.model_dump(), 'profile_origin': origin, 'split': split, 'linked_skincare_ids': [source['record_id'] for source in prompt.refs['skincare']], 'task_fields': prompt.fields, 'tokens': length})
        stats['linked' if prompt.refs['skincare'] else 'makeup_partial'] += 1
        stats['examples'] += 1
        if len({key for step in target['makeup_steps'] for key in step['evidence_ids']}) > 1:
            stats['makeup_completed_from_other_record'] += 1
        if prompt.allowed:
            stats['with_ingredient_targets'] += 1
        purposes[profile.makeup_purpose] += 1
        if service_question:
            stats['service_question_profiles'] += 1
        if origin == 'supported_partial_instruction':
            stats['salvaged_partial_question_examples'] += 1
        skin_counts[len(prompt.refs['skincare'])] += 1
        if any(len(candidate['evidence_ids']) > 1 for candidate in target.get('ingredient_candidates', [])):
            stats['merged_ingredient_examples'] += 1
    if not all(files.values()):
        raise ValueError('All three source-group splits need examples.')
    output.mkdir(parents=True, exist_ok=True)
    for split, lines in files.items():
        (output / f'{split}.jsonl').write_text('\n'.join(lines) + '\n')
    manifest = {'sources': sources, 'file_hashes': {split: hashlib.sha256((output / f'{split}.jsonl').read_bytes()).hexdigest() for split in files}, 'contract': 'ai.guide_contract.build_prompt', 'contract_sha256': hashlib.sha256((ROOT / 'ai/guide_contract.py').read_bytes()).hexdigest(), 'source_parts_sha256': hashlib.sha256((ROOT / 'ai/source_parts.py').read_bytes()).hexdigest()}
    manifest['ingredients_sha256'] = hashlib.sha256((ROOT / 'ai/ingredients.py').read_bytes()).hexdigest()
    (output / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2))
    (output / 'lineage.jsonl').write_text('\n'.join(json.dumps(row, ensure_ascii=False) for row in trace) + '\n')
    report = {'counts': dict(stats), 'splits': {split: len(lines) for split, lines in files.items()}, 'skincare_reference_counts': dict(skin_counts), 'skincare_care_records': sum(map(len, skin_pool.values())), 'skincare_ingredient_role_records': sum(map(len, known_pool.values())), 'purpose_distribution': dict(purposes), 'max_tokens': max(row['tokens'] for row in trace), 'exclusions': dict(reasons), 'partial_supervision': 'Unavailable fields are omitted from the assistant target, not trained as empty answers.', 'source_policy': 'Both makeup and linked skincare/distractor groups stay in one split; original heldout and quarantined records are excluded.'}
    (output / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2));print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, default=ROOT / 'data/training/lora-rationales-2026-10-18/draft')
    parser.add_argument('--model', default='mlx-community/Qwen3-4B-4bit')
    parser.add_argument('--max-length', type=int, default=2048)
    args = parser.parse_args();build(args.output, args.model, args.max_length)
