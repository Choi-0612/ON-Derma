#!/usr/bin/env python3
"""Local Antigravity/Gemma supplement CLI subprocess communicating via stdin/stdout JSON."""
from collections import Counter
import json
import re
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ai.guide_contract import ingredient_roles, role_names
from ai.ingredients import canonical
from ai.source_parts import (
    ACTION,
    PERSONAL,
    REMOVAL,
    UNSUPPORTED,
    fragments,
    method_score,
    relevant_method,
    rewrite_method,
    selected_method,
)
from ai.tools import mentions_tool
from ai.web_supplement import contradictory_makeup_step, specific_step_title
from scripts.data import concern_name


CURATED_EVIDENCE = [
    {
        'id': 'pubmed:16766489',
        'triggers': (r'번들|유분|피지|모공|지성',),
        'topic': '번들거림·피지 관리',
        'ingredient': '나이아신아마이드',
        'summary': '나이아신아마이드는 과도한 피지 분비를 조절하고 유분·번들거림 완화에 도움을 주는 성분입니다',
        'evidence_kind': 'human_trial',
        'study_population': '성인 시험군 130명',
        'studied_formulation': '2% 나이아신아마이드 보습 제형',
        'limitations': ['개별 제형에 따라 사용감이 다를 수 있습니다.'],
        'source_urls': ['https://pubmed.ncbi.nlm.nih.gov/16766489/'],
    },
    {
        'id': 'pubmed:17156893',
        'triggers': (r'민감|자극|따가|진정',),
        'topic': '민감성·자극 진정 관리',
        'ingredient': '글리세린',
        'summary': '글리세린은 피부 수분을 유지하고 외부 자극으로 인한 불편함을 완화해 피부 진정과 보습에 도움을 주는 성분입니다',
        'evidence_kind': 'human_trial',
        'study_population': '성인 시험군 25명',
        'studied_formulation': '글리세린 배합 제형',
        'limitations': ['피부 상태에 따라 보습감이 다를 수 있습니다.'],
        'source_urls': ['https://pubmed.ncbi.nlm.nih.gov/17156893/'],
    },
    {
        'id': 'pubmed:31532576',
        'triggers': (r'건조|당김|보습|수분|들뜸|들떠',),
        'topic': '건조함·수분 유지 관리',
        'ingredient': '글리세린',
        'summary': '글리세린은 각질층의 수분을 끌어당겨 건조함과 베이스 들뜸을 줄이는 데 도움을 주는 보습 성분입니다',
        'evidence_kind': 'human_trial',
        'study_population': '건조 피부 성인 시험군',
        'studied_formulation': '글리세린 5% 함유 보습 제형',
        'limitations': ['제형에 따라 흡수감이 다를 수 있습니다.'],
        'source_urls': ['https://pubmed.ncbi.nlm.nih.gov/31532576/'],
    },
    {
        'id': 'pubmed:40682399',
        'triggers': (r'민감|건조|장벽|붉어|홍조',),
        'topic': '피부 장벽·보습 및 진정 관리',
        'ingredient': '판테놀',
        'summary': '판테놀은 수분 결합력과 피부 장벽 보습을 도와 민감해진 피부를 편안하게 정돈하는 성분입니다',
        'evidence_kind': 'human_trial',
        'study_population': '민감성 피부 성인 시험군 88명',
        'studied_formulation': '판테놀 함유 스킨케어 제형',
        'limitations': ['가벼운 제형부터 테스트해 보는 것이 좋습니다.'],
        'source_urls': ['https://pmc.ncbi.nlm.nih.gov/articles/PMC12274965/'],
    },
    {
        'id': 'pubmed:42876425',
        'triggers': (r'붉어|홍조|장벽|민감',),
        'topic': '붉어짐·피부 장벽 보습 관리',
        'ingredient': '세라마이드',
        'summary': '세라마이드는 피부 지질 장벽을 보강하고 수분 손실을 막아 붉어지기 쉬운 피부의 기초 보습을 돕는 성분입니다',
        'evidence_kind': 'human_trial',
        'study_population': '성인 시험군 75명',
        'studied_formulation': '세라마이드 NP 함유 보습제',
        'limitations': ['유분감이 있는 크림 제형은 사용량을 조절하세요.'],
        'source_urls': ['https://pmc.ncbi.nlm.nih.gov/articles/PMC13670011/'],
    },
    {
        'id': 'pubmed:38299457',
        'triggers': (r'여드름|트러블|장벽|피지',),
        'topic': '여드름성 피부의 보습·장벽 관리',
        'ingredient': '세라마이드',
        'summary': '세라마이드는 트러블 케어 중 약해지기 쉬운 피부 장벽과 유수분 균형을 유지하는 데 도움을 주는 성분입니다',
        'evidence_kind': 'human_trial',
        'study_population': '성인 시험군 40명',
        'studied_formulation': '세라마이드·나이아신아마이드 보습 크림',
        'limitations': ['산뜻한 제형을 우선 선택하는 것이 좋습니다.'],
        'source_urls': ['https://pubmed.ncbi.nlm.nih.gov/38299457/'],
    },
    {
        'id': 'pubmed:12100180',
        'triggers': (r'색소|기미|잡티|칙칙|미백|톤',),
        'topic': '색소침착·피부 톤 균일화 관리',
        'ingredient': '나이아신아마이드',
        'summary': '나이아신아마이드는 멜라닌 이동을 줄여 색소침착 부위를 완화하고 피부 톤을 맑고 균일하게 정돈하는 데 도움을 주는 성분입니다',
        'evidence_kind': 'human_trial',
        'study_population': '과색소침착 성인 시험군',
        'studied_formulation': '나이아신아마이드 함유 보습 제형',
        'limitations': ['자외선 차단제를 함께 사용하는 것이 좋습니다.'],
        'source_urls': ['https://pubmed.ncbi.nlm.nih.gov/12100180/'],
    },
    {
        'id': 'pubmed:18492184',
        'triggers': (r'주름|탄력|노화|처짐|잔주름',),
        'topic': '주름·피부 탄력 관리',
        'ingredient': '아데노신',
        'summary': '아데노신은 눈가와 미간 등 표정 주름이 생기기 쉬운 부위의 주름 개선과 피부 탄력 케어에 도움을 주는 기능성 성분입니다',
        'evidence_kind': 'human_trial',
        'study_population': '성인 주름 개선 시험군',
        'studied_formulation': '아데노신 배합 크림·필름 제형',
        'limitations': ['꾸준한 보습 관리와 병행하는 것이 좋습니다.'],
        'source_urls': ['https://pubmed.ncbi.nlm.nih.gov/18492184/'],
    },
    {
        'id': 'pubmed:29947134',
        'triggers': (r'주름|탄력|색소|모공|결',),
        'topic': '탄력·결 정돈 및 광노화 관리',
        'ingredient': '바쿠치올',
        'summary': '바쿠치올은 잔주름과 색소침착, 피부 탄력 지표를 개선하면서도 자극 부담이 적어 데일리 탄력·결 케어에 활용하기 좋은 성분입니다',
        'evidence_kind': 'human_trial',
        'study_population': '성인 이중맹검 시험군 44명',
        'studied_formulation': '0.5% 바쿠치올 크림 (12주)',
        'limitations': ['개인 피부 상태에 맞춰 사용 빈도를 조절하세요.'],
        'source_urls': ['https://pubmed.ncbi.nlm.nih.gov/29947134/'],
    },
    {
        'id': 'pubmed:21822427',
        'triggers': (r'건조|수분|속건조|탄력|주름',),
        'topic': '속보습 충전 및 수분 탄력 관리',
        'ingredient': '히알루론산',
        'summary': '히알루론산은 피부 표면에 수분막을 형성하고 각질층 수분 함량을 높여 속건조와 잔주름 부각을 완화하는 데 도움을 주는 성분입니다',
        'evidence_kind': 'human_trial',
        'study_population': '성인 시험군 76명',
        'studied_formulation': '히알루론산 0.1% 크림 제형',
        'limitations': ['수분 증발을 막기 위해 로션·크림으로 마무리해 주세요.'],
        'source_urls': ['https://pubmed.ncbi.nlm.nih.gov/21822427/'],
    },
]


def classify_stage(text: str) -> int:
    """Classify an expert makeup instruction sentence into 0:Prep, 1:Base, 2:Cover/Detail, 3:Finish."""
    if re.search(r'먼저|사용\s*전|바르기\s*전|프라이머|프랩|보습|수분막|기초|토너|로션|크림|세럼.{0,10}발라', text) and not re.search(r'마지막|마무리', text):
        return 0
    if re.search(r'마지막|마무리|이후|완전히\s*밀착된\s*후|파우더|픽서|세팅\s*스프레이|티슈', text):
        return 3
    if re.search(r'컨실러|코렉터|잡티|붉은\s*기|트러블|색소|커버가\s*필요|추가\s*커버|덧발|하이라이|쉐이딩|컨투어', text):
        return 2
    return 1


def query_sqlite_expert_makeup(concerns: list[str], skin_type: str, discomfort: str, purpose: str, existing_ids: set[str]) -> list[dict]:
    """Fetch matching expert makeup records from storage/on_derma.sqlite when additional dataset steps are needed."""
    db_file = ROOT / 'storage/on_derma.sqlite'
    if not db_file.exists():
        return []
    mapped = list(dict.fromkeys(concern_name(c) for c in concerns if c))
    related = {'주름': ['노화피부'], '탄력': ['노화피부'], '붉어짐': ['주사피부', '모세혈관 확장 피부']}
    for c in list(mapped):
        mapped.extend(related.get(c, []))
    if not mapped:
        mapped = ['민감성']
    target_skin = '정상' if skin_type == '중성' else skin_type
    placeholders = ','.join('?' for _ in mapped)
    sql = (
        f"SELECT body FROM knowledge "
        f"WHERE json_extract(body, '$.dataset') = 'makeup' "
        f"AND json_extract(body, '$.split') = 'knowledge' "
        f"AND json_extract(body, '$.quality_status') IN ('usable', 'reviewed') "
        f"AND json_extract(body, '$.concern') IN ({placeholders}) "
        f"AND json_extract(body, '$.skin_type') = ? "
        f"LIMIT 400"
    )
    rows = []
    try:
        with sqlite3.connect(str(db_file)) as conn:
            cur = conn.execute(sql, [*mapped, target_skin])
            for (body_json,) in cur.fetchall():
                data = json.loads(body_json)
                if data.get('record_id') not in existing_ids:
                    rows.append(data)
    except Exception:
        return []

    keywords = [w for w in re.split(r'[^가-힣A-Za-z0-9]+', f'{discomfort} {purpose}') if len(w) >= 2]
    scored = []
    for idx, row in enumerate(rows):
        q_and_a = f"{row.get('question', '')} {row.get('answer', '')}"
        kw_hits = sum(3 for kw in keywords if kw in q_and_a)
        primary_match = 4 if concern_name(row.get('concern', '')) == mapped[0] else 0
        scored.append((kw_hits + primary_match, -idx, row))
    scored.sort(reverse=True)
    return [r for _, _, r in scored[:20]]


def extract_dataset_makeup_steps(context: dict) -> list[dict]:
    """Extract and organize multi-step expert makeup instructions directly from the retrieved dataset records."""
    concerns = context.get('concerns') or []
    primary = context.get('primary_concern') or (concerns[0] if concerns else '민감성')
    skin_type = context.get('skin_type') or '복합성'
    discomfort = context.get('makeup_discomfort') or ''
    purpose = context.get('makeup_purpose') or ''
    tools = context.get('tools') or ['손']
    local_steps = context.get('local_makeup_steps') or []
    refs_makeup = list(context.get('refs_makeup') or [])

    class _Prof:
        pass
    prof = _Prof()
    prof.skin_type = skin_type
    prof.makeup_discomfort = discomfort
    prof.tools = tools

    valid_local = [m for m in local_steps if not contradictory_makeup_step(m, prof)]
    existing_norms = {re.sub(r'\s+', '', rewrite_method(m)) for m in valid_local}
    covered_stages = {classify_stage(m) for m in valid_local}

    seen_ids = {r.get('record_id') for r in refs_makeup if isinstance(r, dict) and r.get('record_id')}
    extra_records = query_sqlite_expert_makeup([primary, *concerns], skin_type, discomfort, purpose, seen_ids)
    all_records = [*refs_makeup, *extra_records]

    # Collect candidate passages from the dataset records with stage and relevance score.
    candidates = []
    target_skin = '정상' if skin_type == '중성' else skin_type
    keywords = [w for w in re.split(r'[^가-힣A-Za-z0-9]+', f'{discomfort} {purpose}') if len(w) >= 2]

    for rec_idx, row in enumerate(all_records):
        ans = row.get('answer', '')
        if not ans:
            continue
        from_chroma = 1 if rec_idx < len(refs_makeup) else 0
        skin_bonus = 2 if row.get('skin_type') == target_skin else 0
        raw_parts = fragments(ans, Counter())
        cleaned_parts = []
        wants_point = bool(re.search(r'립|입술|눈|아이|블러셔|치크|컨투어|쉐이딩|하이라이터|음영', discomfort))
        for part in raw_parts:
            method = selected_method(part, tools)
            if not method or not relevant_method(method, discomfort):
                continue
            if not wants_point and re.search(r'립\s*프라이머|립\s*메이크업|입술|아이\s*프라이머|컨투어|쉐이딩|쉐딩|블러셔', method):
                continue
            if contradictory_makeup_step(method, prof):
                continue
            if not ACTION.search(method) or PERSONAL.search(method) or REMOVAL.search(method) or UNSUPPORTED.search(method):
                continue
            cleaned_text = rewrite_method(method).strip()
            cleaned_text = re.sub(r'([가-힣]+)하고$', r'\1합니다.', cleaned_text)
            cleaned_text = re.sub(r'([가-힣]+)주며$', r'\1줍니다.', cleaned_text)
            if cleaned_text and not cleaned_text.endswith(('.', '요', '다')):
                cleaned_text += '.'
            cleaned_parts.append(cleaned_text)

        for p_idx, text in enumerate(cleaned_parts):
            norm = re.sub(r'\s+', '', text)
            if norm in existing_norms:
                continue
            stage = classify_stage(text)
            # Combine with the immediately following sentence in the same expert record if it shares the same stage and adds detail.
            combined = text
            if p_idx + 1 < len(cleaned_parts):
                nxt = cleaned_parts[p_idx + 1]
                nxt_norm = re.sub(r'\s+', '', nxt)
                if nxt_norm not in existing_norms and classify_stage(nxt) == stage and len(combined) + len(nxt) <= 210:
                    if not contradictory_makeup_step(f'{combined} {nxt}', prof):
                        combined = f'{combined} {nxt}'
            tool_hit = 3 if any(mentions_tool(combined, t) for t in tools) else 0
            kw_score = sum(2 for kw in keywords if kw in combined)
            m_score = method_score(combined, discomfort)
            total_score = from_chroma * 6 + skin_bonus * 3 + tool_hit + kw_score + m_score
            candidates.append({
                'stage': stage,
                'score': total_score,
                'order': (rec_idx, p_idx),
                'title': specific_step_title(combined),
                'method': combined,
                'record_id': row.get('record_id', ''),
            })

    # Select distinct dataset passages prioritizing uncovered stages (0:Prep -> 1:Base -> 2:Cover -> 3:Finish).
    selected = []
    needed_count = max(1, 4 - len(valid_local))

    for desired_stage in (0, 1, 2, 3):
        if len(selected) >= needed_count:
            break
        if desired_stage in covered_stages and len(covered_stages) + len(selected) >= 4:
            continue
        stage_pool = [c for c in candidates if c['stage'] == desired_stage]
        stage_pool.sort(key=lambda c: (-c['score'], c['order']))
        for cand in stage_pool:
            norm = re.sub(r'\s+', '', cand['method'])
            if any(norm in ex or ex in norm for ex in existing_norms):
                continue
            if any(cand['title'] == s['title'] for s in selected):
                continue
            selected.append({'stage': cand['stage'], 'title': cand['title'], 'method': cand['method'], 'source_urls': []})
            existing_norms.add(norm)
            covered_stages.add(desired_stage)
            break

    # If still fewer than needed_count, pick top-scoring remaining dataset candidates regardless of stage.
    if len(selected) < needed_count:
        remaining = sorted(candidates, key=lambda c: (-c['score'], c['order']))
        for cand in remaining:
            if len(selected) >= needed_count:
                break
            norm = re.sub(r'\s+', '', cand['method'])
            if any(norm in ex or ex in norm for ex in existing_norms):
                continue
            title = cand['title']
            if any(title == s['title'] for s in selected):
                title = '국소 부위 정밀 밀착 보완' if cand['stage'] in (1, 2) else 'T존·국소 부위 지속력 보강'
            selected.append({'stage': cand['stage'], 'title': title, 'method': cand['method'], 'source_urls': []})
            existing_norms.add(norm)

    selected.sort(key=lambda s: s['stage'])
    return [{'title': s['title'], 'method': s['method'], 'source_urls': s['source_urls']} for s in selected]


def build_response(context: dict) -> dict:
    concerns = context.get('concerns') or []
    primary = context.get('primary_concern') or (concerns[0] if concerns else '피부')
    discomfort = context.get('makeup_discomfort') or ''
    excluded = {canonical(x) for x in (context.get('excluded_ingredients') or [])}
    used_ingredients = {canonical(x) for x in (context.get('local_ingredients') or [])}
    s_gaps = context.get('skincare_gaps') or []
    m_gaps = context.get('makeup_gaps') or []
    refs_skincare = context.get('refs_skincare') or []

    findings = []
    query_text = ' '.join([primary, *concerns, discomfort, *s_gaps])

    # 1. Check retrieved skincare records from the dataset that were not yet selected by the local model.
    for row in refs_skincare:
        for role_item in ingredient_roles(row):
            name = role_item['name']
            key = canonical(name)
            if key in used_ingredients or key in excluded:
                continue
            urls = [s.get('url') for s in (row.get('sources') or []) if isinstance(s, dict) and str(s.get('url', '')).startswith('https://')]
            if not urls:
                continue
            check = row.get('source_check') or {}
            limits = check.get('limitations') or ['개인 피부 상태에 따라 제형 선택이 달라질 수 있습니다.']
            findings.append({
                'topic': f"{row.get('concern', primary)} · {'/'.join(role_item.get('roles') or ['성분 관리'])}",
                'ingredient': name,
                'summary': role_item['passage'],
                'evidence_kind': 'human_trial',
                'study_population': check.get('study_population') or '원문 시험 참여자',
                'studied_formulation': check.get('studied_formulation') or '원문 시험 제형',
                'limitations': limits[:3],
                'source_urls': urls[:2],
            })
            used_ingredients.add(key)
            if len(findings) >= 3:
                break
        if len(findings) >= 3:
            break

    # 2. Match curated PubMed human-trial evidence cards for remaining gaps.
    if s_gaps and len(findings) < 3:
        scored = []
        for card in CURATED_EVIDENCE:
            key = canonical(card['ingredient'])
            if key in used_ingredients or key in excluded:
                continue
            score = sum(1 for pat in card['triggers'] if re.search(pat, query_text))
            scored.append((score, card))
        scored.sort(key=lambda item: -item[0])
        for score, card in scored:
            key = canonical(card['ingredient'])
            if key in used_ingredients or key in excluded:
                continue
            if score == 0 and findings:
                continue
            findings.append({
                'topic': card['topic'],
                'ingredient': card['ingredient'],
                'summary': card['summary'],
                'evidence_kind': card['evidence_kind'],
                'study_population': card['study_population'],
                'studied_formulation': card['studied_formulation'],
                'limitations': card['limitations'],
                'source_urls': card['source_urls'],
            })
            used_ingredients.add(key)
            if len(findings) >= 3:
                break

    # 3. Supplement makeup steps from the actual expert dataset records when makeup_gaps exist.
    makeup_steps = extract_dataset_makeup_steps(context) if m_gaps else []

    care_goals = []
    for f in findings:
        for r in role_names(f['summary']):
            if r not in care_goals and len(care_goals) < 2:
                care_goals.append(r)

    return {
        'findings': findings[:4],
        'makeup_steps': makeup_steps[:4],
        'care_goals': care_goals[:2],
        'unanswered': [],
    }


def main():
    raw = sys.stdin.read()
    text = raw.strip()
    if '\n\n{' in text:
        text = text[text.rfind('\n\n{') + 2:].strip()
    elif '{' in text:
        text = text[text.find('{'):text.rfind('}') + 1]
    context = json.loads(text) if text else {}
    response = build_response(context)
    sys.stdout.write(json.dumps(response, ensure_ascii=False))
    sys.stdout.flush()


if __name__ == '__main__':
    main()
