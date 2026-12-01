import json
import re
from collections import Counter
from pydantic import ValidationError

from ai.ingredients import canonical
from ai.guide_contract import JSON_OUTPUT_RULE, ingredient_roles, mismatched_skin_claim, role_names, source_rationale
from ai.source_parts import ACTION, PERSONAL, PRODUCT, REMOVAL, UNSUPPORTED, fragments, method_title, rewrite_method
from ai.tools import mentions_tool
from backend.schemas import Guide, Step
from scripts.data import CONCERNS, EXCLUSIONS


def parse_json(text, repairs=None):
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    def unique_fields(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f'JSON에 같은 키가 중복되었습니다: {key}')
            result[key] = value
        return result
    payload, end = json.JSONDecoder(object_pairs_hook=unique_fields).raw_decode(text)
    trailing = text[end:].strip()
    if trailing:
        if isinstance(payload, dict) and re.fullmatch(r'}+', trailing):
            if repairs is not None:
                repairs['json_trailing_braces'] += 1
        else:
            raise json.JSONDecodeError('Extra data', text, end)
    return payload


def normalize_evidence_fields(payload, valid_ids, repairs):
    """Correct a known singular key without creating or guessing a source ID."""
    if not isinstance(payload, dict):
        return payload
    for field in ('makeup_steps', 'ingredient_candidates'):
        items = payload.get(field, [])
        if not isinstance(items, list):
            continue
        for item in items:
            if not isinstance(item, dict) or 'evidence_id' not in item:
                continue
            if 'evidence_ids' in item:
                raise ValueError('evidence_id와 evidence_ids를 동시에 출력했습니다. evidence_ids 배열 하나만 사용하세요.')
            key = item['evidence_id']
            if not isinstance(key, str) or key not in valid_ids:
                raise ValueError('단일 출처 필드에 검색되지 않은 근거가 있습니다. 제공된 출처 ID만 사용하세요.')
            item['evidence_ids'] = [item.pop('evidence_id')]
            repairs['evidence_field_aliases'] += 1
    return payload


def candidate_passages(name, rows):
    return [item['passage'] for row in rows for item in ingredient_roles(row) if canonical(item['name']) == canonical(name)]


def method_origins(method, rows):
    return {row['record_id'] for row in rows for part in fragments(row['answer'], Counter())
            if rewrite_method(method) == rewrite_method(part)}


def unsupported_roles(reason, passages):
    supported = set(role_names(' '.join(passages)))
    result = [role for role in role_names(reason) if role not in supported]
    if re.search(r'모공(?:의)?\s*확장(?:에|을)\s*(?:도움|돕|촉진)', reason):
        result.append('모공 확장을 돕는다는 반대 방향의 설명')
    # A moisturizer mention does not establish symptom relief or prevention.
    claims = {
        '붉어짐 완화': r'(?:붉어짐|붉은\s*기|홍조).{0,15}(?:완화|줄|감소)',
        '여드름 예방': r'여드름.{0,10}(?:예방|발생.{0,5}억제)',
        '환경 반응 감소': r'(?:환경|외부).{0,12}반응.{0,10}(?:줄|감소|억제)',
        '모공 축소': r'모공(?:을|의)?\s*(?:축소|수축|수렴|좁)',
    }
    for claim, pattern in claims.items():
        if re.search(pattern, reason) and not any(re.search(pattern, passage) for passage in passages):
            result.append(claim)
    return result


def insufficient_reason(reason, profile):
    return len(reason.strip()) < 30 or not any(term in reason for term in
        (profile.primary_concern, *CONCERNS.get(profile.primary_concern, ())))


def unsupported_quotes(reason, passages):
    if reason.count('‘') != reason.count('’') or reason.count('“') != reason.count('”') or reason.count("'") % 2:
        return True
    quotes = re.findall(r'''‘([^‘’]+)’|“([^“”]+)”|"([^"\n]+)"|'([^'\n]+)' ''', reason, re.X)
    normalized = [re.sub(r'\s+', '', passage) for passage in passages]
    return any(not any(re.sub(r'\s+', '', next(part for part in match if part)) in passage
                       for passage in normalized) for match in quotes)


def repetitive_reason(reason):
    return bool(re.search(r'(.{2,20}?)\1{3,}', re.sub(r'\s+', '', reason)))


def validate_guide(guide, refs, profile=None):
    if any(record['record_id'] in EXCLUSIONS for records in refs.values() for record in records):
        raise ValueError('출처 오류로 검수 대기 중인 참고 자료가 포함되어 있습니다.')
    makeup = {r["record_id"]: r for r in refs["makeup"]}
    skincare = {r["record_id"]: r for r in refs["skincare"]}
    if len({canonical(c.name) for c in guide.ingredient_candidates}) != len(guide.ingredient_candidates):
        raise ValueError('같은 성분을 중복 출력했습니다. 근거를 통합해 한 번만 설명하세요.')
    if len(set(guide.care_goals)) != len(guide.care_goals):
        raise ValueError('관리 목표를 중복 출력했습니다.')
    care_roles = {role for row in skincare.values() for role in role_names(row['answer'])}
    for goal in guide.care_goals:
        if not canonical(goal).startswith('raw:'):
            raise ValueError('스킨케어 관리 목표에 역할 대신 성분 이름을 출력했습니다.')
        if set(role_names(goal)) - care_roles:
            raise ValueError('스킨케어 관리 목표에 근거 없는 역할이 포함되어 있습니다.')
    methods = [re.sub(r'\s+', '', step.method) for step in guide.makeup_steps]
    if len(set(methods)) != len(methods):
        raise ValueError('같은 메이크업 동작을 중복 출력했습니다.')
    for step in guide.makeup_steps:
        if not set(step.evidence_ids) <= makeup.keys():
            raise ValueError(f"메이크업 단계에 검색되지 않은 근거가 있습니다: {sorted(set(step.evidence_ids) - makeup.keys())}")
        if PERSONAL.search(step.method):
            raise ValueError('메이크업 방법에 원본 인물의 나이·성별·피부톤 정보가 섞였습니다.')
        if REMOVAL.search(step.method):
            raise ValueError('클렌징·제거 방법을 메이크업 도포 단계로 사용했습니다.')
        if UNSUPPORTED.search(step.method):
            raise ValueError('메이크업 동작에 성분 효능이나 검수하지 않은 주장을 추가했습니다.')
        title_products = {p.casefold() for p in PRODUCT.findall(step.title)} - {'베이스'}
        method_products = {p.casefold() for p in PRODUCT.findall(step.method)}
        if title_products and method_products and not title_products.intersection(method_products):
            raise ValueError('메이크업 단계 제목의 제품과 실제 동작의 제품이 다릅니다.')
        # Detect definite citation swaps for copied/rephrased source passages.
        origins = method_origins(step.method, makeup.values())
        if origins and not set(step.evidence_ids) <= origins:
            raise ValueError('메이크업 동작 문장을 실제로 담은 자료와 근거 ID가 다릅니다.')
    for candidate in guide.ingredient_candidates:
        if not set(candidate.evidence_ids) <= skincare.keys():
            raise ValueError(f"성분에 검색되지 않은 스킨케어 근거가 있습니다: {sorted(set(candidate.evidence_ids) - skincare.keys())}")
        if canonical(candidate.name).startswith("raw:"):
            raise ValueError(f"성분 사전에서 확인되지 않은 이름: {candidate.name}")
        if not all(candidate_passages(candidate.name, [skincare[key]]) for key in candidate.evidence_ids):
            raise ValueError("연결된 스킨케어 답변이 해당 성분의 추천 근거로 확인되지 않습니다.")
        if re.fullmatch(r"(?:제시된 |검색된 |참고한 |해당 )?(?:스킨케어 )?(?:자료|검색 자료)(?:에|에서) (?:언급된|등장한|포함된|확인한) 성분(?:입니다|이에요)[.!。]?", candidate.reason.strip()):
            raise ValueError("성분 추천 이유가 단순 언급으로 끝났습니다. 사용자 고민과 자료에 설명된 성분 역할을 연결하세요.")
        if profile and insufficient_reason(candidate.reason, profile):
            raise ValueError(f"성분 추천 이유에 사용자 고민({profile.primary_concern})과의 연결이 없습니다.")
        if profile and mismatched_skin_claim(candidate.reason, profile.skin_type):
            raise ValueError('성분 설명에 문진과 다른 피부 타입의 적합성 주장을 옮겼습니다.')
        passages = candidate_passages(candidate.name, [skincare[key] for key in candidate.evidence_ids])
        if repetitive_reason(candidate.reason):
            raise ValueError('같은 성분 설명을 반복 출력했습니다.')
        if unsupported_quotes(candidate.reason, passages):
            raise ValueError('성분 설명의 인용문이 실제 해당 성분의 근거 구절과 다릅니다.')
        for role in unsupported_roles(candidate.reason, passages):
            raise ValueError(f"성분 추천 이유의 '{role}' 역할이 해당 성분 근거 구절에 없습니다. 그 표현을 삭제하고 원문 역할만 설명하세요.")
        for key in candidate.evidence_ids:
            notice = skincare[key].get('scope_notice')
            if notice and notice not in candidate.reason:
                candidate.reason += ' ' + notice
    if profile:
        methods = " ".join(step.method for step in guide.makeup_steps)
        for step in guide.makeup_steps:
            repeats_profile = step.method.strip() == profile_summary(profile)
            profile_labels = re.search(r'고민\s*[·:]|화장할 때의 불편함', step.method)
            action = re.search(r'바르|바를|바릅|발라|덧발|두드|눌러|누르|펴|도포|쓸|블렌딩|레이어링', step.method)
            if repeats_profile or profile_labels and not action:
                raise ValueError("메이크업 방법에 문진 요약을 반복했습니다. 제품을 바르는 구체적인 동작을 작성하세요.")
            if not ACTION.search(step.method):
                raise ValueError('메이크업 단계에 실제 바르는 동작이 없습니다.')
        if not any(mentions_tool(methods, tool) for tool in profile.tools):
            raise ValueError("사용자가 선택한 도구가 메이크업 방법에 반영되지 않았습니다.")
        for tool in ("퍼프", "브러시", "손"):
            if tool not in profile.tools and mentions_tool(methods, tool):
                raise ValueError(f"사용자가 선택하지 않은 {tool}를 사용하도록 안내했습니다.")
        # Personal attributes come only from the structured questionnaire.
        guide.profile_summary = profile_summary(profile)
    internal_fields = ("allowed_ingredients", "ingredient_candidates", "evidence_ids", "record_id", "profile_summary", "JSON", "schema", "Pydantic")
    guide.limitations = [text for text in guide.limitations if not any(field in text for field in internal_fields) and not all(word in text for word in ('가격', '제품명', '링크'))]
    if not guide.ingredient_candidates:
        notice = "검색된 자료에서 확인한 성분이 부족해 성분 후보를 제시하지 못했습니다."
        if notice not in guide.limitations:
            guide.limitations.append(notice)
    return guide


def profile_summary(profile):
    return f"{', '.join(profile.concerns)} 고민 · {profile.skin_type} · {profile.makeup_purpose} · {', '.join(profile.tools)} 사용. 화장할 때의 불편함: {profile.makeup_discomfort}"


def retry_request(prompt, profile, guide, error):
    """Use the same correction request in serving and repair supervision."""
    refs, reference_keys, allowed = prompt.refs, prompt.reference_keys, prompt.allowed
    citation_rule, tool_rule = prompt.citation_rule, prompt.tool_rule
    repair_passages, hint_count = {}, 0
    repair_note = JSON_OUTPUT_RULE + f" 이전 출력 검증 오류: {error}. {citation_rule} {tool_rule} 위 답변에서 오류가 난 부분만 수정하고, 올바른 문장·성분·관리 목표는 유지한 전체 JSON을 반환하세요. 성분은 {[candidate['name'] for candidate in allowed]} 중에서만 고르고 새 성분을 추가하지 마세요. 근거 ID는 그 동작 문장이 실제로 있는 자료의 ID를 사용하세요."
    if guide is not None and '동작 문장을 실제로 담은 자료' in str(error):
        corrections = []
        for index, step in enumerate(guide.makeup_steps):
            origins = method_origins(step.method, refs['makeup'])
            if origins and not set(step.evidence_ids) <= origins:
                corrections.append({'step_index': index, 'method': step.method,
                                    'evidence_ids': [reference_keys[key] for key in sorted(origins)]})
        repair_note += '\n다음 동작의 evidence_ids를 아래 실제 출처로 수정하세요: ' + json.dumps(corrections, ensure_ascii=False)
        hint_count += len(corrections)
    if '관리 목표' in str(error):
        roles = sorted({role for row in refs['skincare'] for role in role_names(row['answer'])})
        repair_note += f' 관리 목표는 근거에서 확인한 {roles} 중 최대 2개로 작성하세요.'
    if '성분' in str(error):
        repair_note += f" 성분은 {[candidate['name'] for candidate in allowed]} 중에서만 고르세요. 각 reason에 '{profile.primary_concern}' 고민을 명시하고 supporting_passages의 해당 성분 역할을 연결하세요. 성분을 새로 추가하지 말고 허용된 성분의 설명과 근거를 수정하세요."
    if any(issue in str(error) for issue in ('선택한 도구가', '선택하지 않은', '실제 바르는 동작', '메이크업 동작을 중복')):
        passages = []
        for record in refs['makeup']:
            sentences = re.split(r'(?<=[.!?。])\s+|\n', record['answer'][:1600])
            selected = [sentence for sentence in sentences if any(mentions_tool(sentence, tool) for tool in profile.tools) and re.search(r'바르|바를|바릅|바름|발라|도포|블렌딩|두드|눌|쓸|펴|소량', sentence) and not any(mentions_tool(sentence, tool) for tool in ('손', '퍼프', '브러시') if tool not in profile.tools) and not re.search(r'대신|사용하지|피해야|피하는', sentence)]
            if selected:
                repair_passages[record['record_id']] = selected[:3]
                passages.append({'record_id': reference_keys[record['record_id']], 'sentences': selected[:3]})
        repair_note += '\n다음은 선택한 도구를 실제로 적용하는 원문 구절입니다. 해당 도구로 베이스·커버·마무리를 수행하는 단계를 적어도 하나 작성하고 그 구절의 근거 ID를 연결하세요. ' + json.dumps(passages, ensure_ascii=False)
    return repair_note, repair_passages, hint_count


def generate_guide(model, profile, refs, seed=42):
    if not refs["makeup"]:
        raise ValueError("선택한 고민의 검수 가능한 메이크업 자료가 없습니다. 문진의 고민을 수정해 주세요.")
    from ai.guide_contract import build_prompt, complete_partial
    prompt = build_prompt(profile, refs)
    refs, reference_keys = prompt.refs, prompt.reference_keys
    if not refs['makeup']:
        raise ValueError('선택한 조건에 맞는 실제 메이크업 동작 근거를 찾지 못했습니다.')
    actual_ids = {key: record_id for record_id, key in reference_keys.items()}
    messages = prompt.messages
    repair_passages = {}
    retry_hints = Counter()
    for attempt in range(2):
        raw = model.generate(messages, seed=seed + attempt)
        repairs = Counter(retry_hints)
        guide = None
        try:
            payload = normalize_evidence_fields(parse_json(raw, repairs), {*actual_ids, *reference_keys}, repairs)
            guide = Guide.model_validate(complete_partial(payload, prompt.fields))
            for item in [*guide.makeup_steps, *guide.ingredient_candidates]:
                item.evidence_ids = [actual_ids.get(key, key) for key in item.evidence_ids]
            citation_pattern = r'(?<![A-Za-z0-9])(?:' + '|'.join(actual_ids) + r')(?![A-Za-z0-9])'
            for step in guide.makeup_steps:
                step.method = re.sub(citation_pattern, '참고 자료', step.method)
            for candidate in guide.ingredient_candidates:
                candidate.reason = re.sub(citation_pattern, '참고 자료', candidate.reason)
                if set(candidate.evidence_ids) <= {r['record_id'] for r in refs['skincare']}:
                    passages = candidate_passages(candidate.name, [r for r in refs['skincare'] if r['record_id'] in candidate.evidence_ids])
                    missing_concern = insufficient_reason(candidate.reason, profile)
                    unsupported_role = bool(unsupported_roles(candidate.reason, passages))
                    if passages and (missing_concern or unsupported_role or mismatched_skin_claim(candidate.reason, profile.skin_type) or unsupported_quotes(candidate.reason, passages) or repetitive_reason(candidate.reason)):
                        candidate.reason = source_rationale(candidate.name, profile.primary_concern, passages, profile.skin_type) or f"{candidate.name} 성분의 {'·'.join(role_names(' '.join(passages)))} 역할을 {profile.primary_concern} 고민의 관리 방향에 참고했어요."
                        repairs['ingredient_explanations'] += 1
            goals = []
            for goal in guide.care_goals:
                if canonical(goal).startswith('raw:'):
                    goals.append(goal)
                else:
                    goals.extend(role for passage in candidate_passages(goal, refs['skincare']) for role in role_names(passage))
            goals = list(dict.fromkeys(goals))[:2]
            if goals != guide.care_goals:
                repairs['care_goals'] += 1
            guide.care_goals = goals
            if repair_passages:
                repairs['tool_steps'] += 1
                original_steps = guide.makeup_steps
                guide.makeup_steps = [step for step in original_steps if not any(mentions_tool(step.method, tool) for tool in ('손', '퍼프', '브러시') if tool not in profile.tools)]
                if len(guide.makeup_steps) < len(original_steps):
                    guide.limitations.append('선택한 도구로 설명할 수 있는 단계만 안내했습니다.')
                quoted = False
                for step in guide.makeup_steps:
                    if any(mentions_tool(step.method, tool) for tool in profile.tools):
                        supported = [(key, sentence) for key in step.evidence_ids for sentence in repair_passages.get(key, [])]
                        if supported:
                            step.evidence_ids, step.method = [supported[0][0]], supported[0][1]
                            quoted = True
                if not quoted:
                    key, sentences = next(iter(repair_passages.items()))
                    step = Step(title='선택한 도구 적용 방법', method=sentences[0], evidence_ids=[key])
                    if len(guide.makeup_steps) < 10:
                        guide.makeup_steps.append(step)
                    else:
                        guide.makeup_steps[-1] = step
                guide.limitations.append('선택한 도구의 사용 방법은 참고 자료의 원문 구절로 보완했습니다.')
                unique = {}
                for step in guide.makeup_steps:
                    unique.setdefault(re.sub(r'\s+', '', step.method), step)
                guide.makeup_steps = list(unique.values())
            for step in guide.makeup_steps:
                title = method_title(step.method)
                if step.title != title:
                    repairs['display_titles'] += 1
                step.title = title
            guide = validate_guide(guide, refs, profile)
            if isinstance(getattr(model, 'last_metrics', None), dict):
                model.last_metrics['guide_repairs'] = dict(repairs)
            return guide
        except (ValueError, TypeError) as exc:
            from backend.config import ROOT
            report_dir = ROOT / "data/reports"
            report_dir.mkdir(parents=True, exist_ok=True)
            detail = exc.errors(include_input=False, include_context=False, include_url=False) if isinstance(exc, ValidationError) else str(exc)
            with (report_dir / "validation_failures.jsonl").open("a") as stream:
                stream.write(json.dumps({"attempt": attempt + 1, "type": type(exc).__name__, "detail": detail}, ensure_ascii=False) + "\n")
            if attempt:
                raise ValueError("모델 출력 검증에 실패했습니다. 다시 시도해 주세요.") from exc
            repair_note, repair_passages, hint_count = retry_request(prompt, profile, guide, exc)
            if hint_count:
                retry_hints['citation_retry_hints'] += hint_count
            messages.extend([{"role": "assistant", "content": raw}, {"role": "user", "content": repair_note}])
