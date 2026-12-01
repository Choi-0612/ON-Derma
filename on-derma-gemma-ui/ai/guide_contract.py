"""Dataset-shaped questions and the same compact prompt for training and serving."""
from collections import Counter
from dataclasses import dataclass
import json
import re

from ai.ingredients import ALIASES, canonical, present_in_text, skincare_source_text, supporting_passages
from ai.source_parts import PERSONAL, PRODUCT, fragments, method_score, method_title, relevant_method, requested_products, selected_method
from ai.tools import TOOL_TERMS, mentions_tool

ROLE_RULES = {
    '피지 조절': r'피지(?:를)?\s*(?:분비(?:를)?\s*)?(?:조절|억제)',
    '장벽 강화': r'장벽(?:을|의)?\s*강화',
    '장벽 관리': r'장벽(?:을|의)?\s*(?:관리|보호)',
    '보습': r'보습|수분(?:을)?\s*(?:공급|유지)',
    '각질 제거': r'각질(?:을)?\s*(?:제거|정돈)',
    '피부 진정': r'(?:피부(?:를)?\s*)?진정',
    '미백': r'미백|멜라닌(?:의)?\s*(?:생성|이동)?(?:을|를)?\s*억제',
    '탄력 개선': r'탄력(?:을|의)?\s*개선',
    '주름 개선': r'주름(?:을|의)?\s*개선',
    '항산화': r'항산화',
    '피부 보호': r'피부(?:를)?\s*보호',
}
UNSAFE = re.compile(r'완치|치료|의약|경구|레이저|입증|부작용.{0,5}없|\d{2}대|남성|여성|갱년기|임신|폐경')
GENERIC_INGREDIENT = re.compile(r'세라마이드(?!엔피|\s*NP)|비타민\s*C|펩타이드|시카|병풀(?!추출물)|레티노이드|티트리|트라넥삼|트라넥사', re.I)
# These source claims need separate review; their presence is not efficacy evidence.
SOURCE_CLAIM = re.compile(r'혈관|염증|항염|콜라겐\s*손상|극대화')


JSON_OUTPUT_RULE = '응답은 마크다운이나 설명 없이 완결된 JSON 객체 하나로 작성한다. 마지막 항목 뒤에 쉼표를 붙이지 않는다. makeup_steps의 모든 항목에는 title(문자열), method(문자열), evidence_ids(출처 ID 문자열의 배열)가 필수다. ingredient_candidates의 모든 항목에는 name, reason, evidence_ids가 필수다. 출처 필드는 반드시 복수형 evidence_ids이며 단일 출처도 ["M1"]처럼 배열로 쓴다. 메이크업에는 M 출처, 성분에는 S 출처를 쓴다.'


def role_names(text):
    found = [(match.start(), role) for role, pattern in ROLE_RULES.items() if (match := re.search(pattern, text))]
    return [role for _, role in sorted(found)]


def dataset_question(profile):
    from backend.skin_type import assessment_context
    purpose = {'중요한 날': '비즈니스/공식행사', '자연스러운 커버': '데일리', '오래 유지되는 화장': '데일리'}.get(profile.makeup_purpose, profile.makeup_purpose)
    text = f"피부 고민은 {', '.join(profile.concerns)}이며 우선 고민은 {profile.primary_concern}입니다. 피부 타입은 {profile.skin_type}입니다. {purpose} 메이크업을 합니다. 사용하는 도구는 {', '.join(profile.tools)}입니다. {profile.makeup_discomfort}"
    if profile.makeup_purpose != purpose:
        text += f" 원하는 표현은 {profile.makeup_purpose}입니다."
    if profile.excluded_ingredients:
        text += f" 제외할 성분은 {', '.join(profile.excluded_ingredients)}입니다."
    return text + assessment_context(profile.skin_type_assessment) + ' 이 조건에 맞는 메이크업 방법과 근거가 있는 스킨케어 관리 방향을 알려주세요.'


def ingredient_roles(row):
    """Keep a role-bearing passage, not a name-only mention or treatment claim."""
    result = []
    # A role belonging to a subsequent moisturizer is not a role of the named acid.
    names_pattern = '|'.join(re.escape(name) for names in ALIASES.values() for name in names)
    boundary = r'(?:하고|하며|이고|이며),?\s*(?=(?:' + names_pattern + '|' + GENERIC_INGREDIENT.pattern + r'|(?:논코메도제닉\s*)?보습제))'
    # A comma-separated ingredient list stays together. Splitting A,B into two
    # fragments would incorrectly attach a shared or neighbouring role to B.
    clauses = re.split(r'(?<=[.!?。])\s+|\n|[;；]|(?<=하고),\s*|(?<=하며),\s*|(?:그리고|또한)\s+|' + boundary, skincare_source_text(row), flags=re.I)
    for names in ALIASES.values():
        for passage in clauses:
            passage = passage.strip()
            if not supporting_passages(names[0], passage):
                continue
            roles = role_names(re.sub(r'보습\s*단계에서|수분\s*공급\s*후', '', passage))
            # Shared lists don't establish which role belongs to which ingredient.
            if not roles or UNSAFE.search(passage) or SOURCE_CLAIM.search(passage) or PERSONAL.search(passage) or re.search(r'비타민\s*C|펩타이드|아젤라|트라넥사|두 성분|이러한', passage, re.I):
                continue
            if sum(present_in_text(other[0], passage) for other in ALIASES.values()) != 1:
                continue
            subject = '|'.join(re.escape(alias) for alias in names)
            if re.search('(?:' + subject + r')(?:\([^)]*\))?(?:과|와|이나|나|및)(?!\s*같은(?:\s|성분))', passage, re.I):
                continue
            if re.search(r'자외선\s*차단제|(?:과|와)\s*(?:\S+\s+){0,2}(?:보습제|보습\s*크림)', passage):
                continue
            if re.search(r'사용\s*(?:시|중|후|할 때).{0,30}보습', passage):
                continue
            generic = GENERIC_INGREDIENT.findall(passage)
            if generic and not (names[0] == '병풀추출물' and all(name == '시카' for name in generic)):
                continue
            if len(passage) > 250:
                continue
            result.append({'name': names[0], 'passage': passage, 'roles': roles})
            break
    return result


def skincare_parts(row):
    ingredients = ingredient_roles(row)
    passages, goals = [], []
    for passage in re.split(r'(?<=[.!?。])\s+|\n', skincare_source_text(row)):
        found = role_names(passage)
        if found and not UNSAFE.search(passage) and not SOURCE_CLAIM.search(passage) and not PERSONAL.search(passage) and not re.search(r'피해야|사용하지|추천하지|주의', passage) and len(passage) <= 250:
            passages.append(passage)
            goals.extend(found)
        if len(passages) == 2:
            break
    return {'ingredients': ingredients, 'passages': passages, 'goals': list(dict.fromkeys(goals))[:2]}


def mismatched_skin_claim(text, skin_type):
    if skin_type is None:
        return False
    claimed = re.findall(r'(건성|지성|복합성|중성|정상)\s*피부[^.!?。,\n]{0,10}(?:적합|추천|권장)', text)
    normalize = lambda value: '중성' if value == '정상' else value
    return any(normalize(value) != normalize(skin_type) for value in claimed)


def source_rationale(name, concern, passages, skin_type=None):
    names = ALIASES.get(canonical(name), [name])
    subject = '|'.join(re.escape(alias) for alias in names)
    for passage in sorted(passages, key=lambda text: (not re.search('(?:' + subject + r')(?:\([^)]*\))?(?:은|는|이|가)\s', text), len(text))):
        if mismatched_skin_claim(passage, skin_type):
            continue
        text = re.sub(r"[‘’“”\"']", '', passage).strip()
        # Complete only a retained coordinated verb; do not invent the removed claim.
        text = re.sub(r'(?:하고|하며)$', '합니다.', text)
        if not re.search(r'(?:다|요)[.!。]?$', text) or len(text) > 200:
            continue
        if UNSAFE.search(text) or SOURCE_CLAIM.search(text):
            continue
        if re.search('(?:' + subject + r')(?:\([^)]*\))?(?:과|와|이나|나|및)(?!\s*같은(?:\s|성분))', text):
            continue
        if not any(canonical(item['name']) == canonical(name) for item in ingredient_roles({'answer': text})):
            continue
        return f"{text} {concern} 고민에서는 이 역할을 기준으로 관리 후보를 골랐어요."
    return None


@dataclass
class GuidePrompt:
    messages: list
    refs: dict
    reference_keys: dict
    allowed: list
    tool_rule: str
    citation_rule: str
    fields: list


def build_prompt(profile, refs):
    prepared = {'makeup': [], 'skincare': []}
    for row in refs['makeup']:
        parts = fragments(row['answer'], Counter())
        parts = [selected_method(part, profile.tools) for part in parts]
        parts = [part for part in parts if part and relevant_method(part, profile.makeup_discomfort)]
        wanted = requested_products(profile.makeup_discomfort)
        if wanted and not any(wanted.intersection(requested_products(part)) for part in parts):
            continue
        # Rank by the requested product/problem, retaining source order for ties.
        parts = sorted(enumerate(parts), key=lambda item: (-method_score(item[1], profile.makeup_discomfort), item[0]))
        parts = [part for _, part in parts]
        if parts and not any(mentions_tool(parts[0], tool) for tool in profile.tools):
            anchor = next((part for part in parts[1:] if any(mentions_tool(part, tool) for tool in profile.tools)), None)
            if anchor:
                parts = [parts[0], anchor, *[part for part in parts[1:] if part != anchor]]
        selected = []
        for part in parts:
            if part in selected:
                continue
            if len('\n'.join([*selected, part])) <= 650:
                selected.append(part)
            if len(selected) == 2:
                break
        if not selected:
            continue
        # Relevance chooses the passages; their original order supplies the steps.
        original = fragments(row['answer'], Counter())
        positions = {selected_method(part, profile.tools): index for index, part in enumerate(original)}
        answer = '\n'.join(sorted(selected, key=positions.__getitem__))
        prepared['makeup'].append(dict(row, answer=answer))
    if prepared['makeup'] and not any(mentions_tool(row['answer'], tool) for row in prepared['makeup'][:2] for tool in profile.tools):
        anchor = next((row for row in prepared['makeup'][2:] if any(mentions_tool(row['answer'], tool) for tool in profile.tools)), None)
        if anchor:
            prepared['makeup'] = [prepared['makeup'][0], anchor, *prepared['makeup'][1:]]
    prepared['makeup'] = prepared['makeup'][:2]
    for row in refs['skincare']:
        parts = skincare_parts(row)
        if parts['ingredients'] or parts['passages']:
            passages = [item['passage'] for item in parts['ingredients'][:2]] + parts['passages']
            prepared['skincare'].append(dict(row, answer='\n'.join(dict.fromkeys(passages)), ingredient_explanations=[], roles=parts['ingredients'][:2], care_roles=parts['goals']))
        if len(prepared['skincare']) == 2:
            break
    keys = {row['record_id']: f'{prefix}{i + 1}' for kind, prefix in (('makeup', 'M'), ('skincare', 'S')) for i, row in enumerate(prepared[kind])}
    allowed = []
    excluded = {canonical(name) for name in profile.excluded_ingredients}
    for row in prepared['skincare']:
        for item in row['roles']:
            if canonical(item['name']) in excluded:
                continue
            previous = next((candidate for candidate in allowed if candidate['name'] == item['name']), None)
            passage = {'record_id': keys[row['record_id']], 'text': item['passage']}
            if previous:
                previous['evidence_ids'].append(keys[row['record_id']]); previous['supporting_passages'].append(passage)
                previous['roles'] = list(dict.fromkeys([*previous['roles'], *item['roles']]))
            else:
                allowed.append({'name': item['name'], 'roles': item['roles'], 'evidence_ids': [keys[row['record_id']]], 'supporting_passages': [passage]})
    allowed = allowed[:3]
    fields = ['profile_summary', 'makeup_steps']
    if prepared['skincare']:
        fields.append('care_goals')
    if allowed:
        fields.append('ingredient_candidates')
    references = {kind: [{'record_id': keys[row['record_id']], 'answer': row['answer']} for row in rows] for kind, rows in prepared.items()}
    summary = f"{', '.join(profile.concerns)} 고민 · {profile.skin_type} · {profile.makeup_purpose} · {', '.join(profile.tools)} 사용. 화장할 때의 불편함: {profile.makeup_discomfort}"
    example = {'profile_summary': summary}
    methods = [(row, part) for row in prepared['makeup'] for part in row['answer'].split('\n')]
    anchors = [(row, part) for row, part in methods if any(mentions_tool(part, tool) for tool in profile.tools)]
    if methods:
        product_anchors = [(row, part) for row, part in anchors if PRODUCT.search(part)]
        row, part = min(product_anchors or anchors or methods,
                        key=lambda item: (-method_score(item[1], profile.makeup_discomfort), len(item[1])))
        example['makeup_steps'] = [{'title': method_title(part), 'method': part, 'evidence_ids': [keys[row['record_id']]]}]
    if prepared['skincare']:
        example['care_goals'] = list(dict.fromkeys(role for row in prepared['skincare'] for role in row['care_roles']))[:2]
    if allowed:
        explanations = [(item, source_rationale(item['name'], profile.primary_concern, [p['text'] for p in item['supporting_passages']], profile.skin_type)) for item in allowed]
        item, reason = next(((item, text) for item, text in explanations if text), explanations[0])
        reason = reason or f"{item['name']} 성분은 {profile.primary_concern} 고민의 {'·'.join(item['roles'])} 관리 방향에 참고할 수 있어요."
        example.update(ingredient_candidates=[{'name': item['name'], 'reason': reason, 'evidence_ids': item['evidence_ids']}])
    tool_rule = f"사용 가능한 도구는 {', '.join(profile.tools)}뿐이다. " + ' '.join(f"{'·'.join(TOOL_TERMS[tool])}는 선택되지 않았으므로 쓰지 않는다." for tool in TOOL_TERMS if tool not in profile.tools)
    if '손' not in profile.tools:
        tool_rule += ' 손·손가락·손끝·손바닥은 선택되지 않았으므로 사용하지 않는다.'
    citation_rule = f"메이크업 근거: {[keys[row['record_id']] for row in prepared['makeup']]}. 스킨케어 근거: {[keys[row['record_id']] for row in prepared['skincare']]}."
    instruction = f"첫 문장에서 성분의 구체적인 역할을 설명하고 '{profile.primary_concern}' 고민의 관리 방향에 연결한다. 문진에 없는 증상이나 화장 자극을 추측하지 않는다. 근거의 역할을 확대하거나 다른 성분의 역할을 옮기지 않는다. 인용문을 만들지 말고 해당 성분의 역할과 선택 이유를 1~2문장으로 설명한다."
    system = JSON_OUTPUT_RULE + ' ON.Derma의 한국어 JSON 답변을 작성한다. 질문의 제품·불편함에 맞는 근거를 골라 재작성한다. 원문 사례의 나이·성별·피부톤을 사용자에게 옮기지 않는다. ' + tool_rule + ' 메이크업은 실제 바르는 동작을 최대 4단계로 설명한다. 근거의 사용 전·그 다음·마지막 순서를 지킨다. 같은 제품의 대안이나 같은 도포 동작은 한 단계로 통합한다. 제목의 제품과 동작을 맞추고 클렌징·문진 요약·증상 설명을 방법으로 쓰지 않는다. 각 단계의 실제 출처 ID를 연결한다. 같은 단계·관리 목표를 반복하지 않는다. 동일 성분은 여러 출처를 통합해 한 번만 출력한다. 성분은 allowed_ingredients의 이름·roles·근거만 사용하며 다른 제품의 역할을 옮기지 않는다. 관리 목표는 최대 2개다. 첫 문장에서 성분의 구체적인 역할을 사용자 고민과 연결한다. 가격·제품명·링크·치료 효과는 생성하지 않는다. output_fields에 지정된 필드만 작성한다. 요청하지 않은 필드는 빈 답변으로 채우지 않는다.'
    context = {'question': dataset_question(profile), 'references': references, 'allowed_ingredients': allowed, 'output_fields': fields, 'output_example': example, 'ingredient_reason_instruction': instruction}
    messages = [{'role': 'system', 'content': system}, {'role': 'user', 'content': citation_rule + '\n' + json.dumps(context, ensure_ascii=False)}]
    return GuidePrompt(messages, prepared, keys, allowed, tool_rule, citation_rule, fields)


def complete_partial(payload, fields):
    """Unrequested fields have no training target; defaults are added only for cards."""
    payload = dict(payload)
    for field in ('care_goals', 'ingredient_candidates', 'limitations'):
        if field not in fields:
            payload.setdefault(field, [])
    return payload
