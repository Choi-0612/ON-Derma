import json

from ai.guide_contract import ingredient_roles, source_rationale
from ai.generate import validate_guide
from backend.config import ROOT
from backend.schemas import Guide
from scripts.data import EXCLUSIONS
from tests.test_generate import refs


def test_supplemental_evidence_keeps_limits_in_the_candidate_explanation():
    rows = [json.loads(line) for line in (ROOT / 'data/catalog/supplemental_skincare.jsonl').read_text().splitlines()]
    assert {row['concern'] for row in rows} == {'민감성', '건조'}
    assert len({row['source_group_id'] for row in rows}) == len(rows)
    for row in rows:
        assert row['record_id'] not in EXCLUSIONS
        assert row['split'] == 'knowledge' and row['quality_status'] == 'usable'
        assert row['source_check']['limitations']
        source, = row['sources']
        assert source['url'] == f"https://pubmed.ncbi.nlm.nih.gov/{source['pmid']}/"
        assert source['doi'].startswith('10.') and 'xxxx' not in source['doi']
        ingredient, = ingredient_roles(row)
        assert ingredient['name'] in {'글리세린', '나이아신아마이드'}
        reason = source_rationale(ingredient['name'], row['concern'], [ingredient['passage']], '지성')
        assert reason and '일반화할 수는 없습니다' in reason
        assert '장벽 강화' not in ingredient['roles']


def test_source_scope_notice_survives_model_summary_without_duplication(profile, guide_data):
    references = refs()
    notice = '특정 시험 제형의 결과로, 모든 피부 타입이나 시판 제품의 동일한 효과를 뜻하지는 않습니다.'
    references['skincare'][0]['scope_notice'] = notice
    guide = validate_guide(Guide.model_validate(guide_data), references, profile)
    assert notice in guide.ingredient_candidates[0].reason
    guide = validate_guide(guide, references, profile)
    assert guide.ingredient_candidates[0].reason.count(notice) == 1
