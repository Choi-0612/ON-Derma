import copy
import json

import pytest

from ai.generate import unsupported_roles, validate_guide
from ai.guide_contract import build_prompt, ingredient_roles, source_rationale
from ai.ingredients import skincare_source_text
from backend.schemas import Guide
from scripts.data import normalize_record
from scripts.prepare_linked_sft import source_profile
from tests.test_generate import refs
from tests.test_linked_sft import makeup


def test_original_ingredient_sections_reach_prompt_without_problem_analysis():
    data = {'info': {'id': 'x', 'source_survey_id': 'x', 'question': '붉어짐 관리',
                     'answer': '부드럽게 관리하세요.', 'target_concern': '붉어짐', 'evidence_sources': ['PMID:16029679']},
            'chain_of_thought': [{'step': 1, 'title': '문제 분석', 'content': '원본 인물의 생활 정보'},
                                 {'step': 2, 'title': '성분 선택 및 근거 제시',
                                  'content': '판테놀은 수분을 유지하여 보습에 도움을 줍니다.'}]}
    row = normalize_record('skincare', data, 'test')
    assert row['answer'] == data['info']['answer']
    assert '수분을 유지' in skincare_source_text(row)
    assert '생활 정보' not in skincare_source_text(row)
    own = makeup(); profile = source_profile(own)
    prompt = build_prompt(profile, {'makeup': [own], 'skincare': [row]})
    ctx = json.loads(prompt.messages[1]['content'].split('\n', 1)[1])
    assert prompt.allowed[0]['name'] == '판테놀'
    assert '수분을 유지' in ctx['references']['skincare'][0]['answer']
    assert '수분을 유지' in ctx['output_example']['ingredient_candidates'][0]['reason']
    # Validation must see only sections actually supplied to the model.
    assert prompt.refs['skincare'][0]['ingredient_explanations'] == []


def test_comma_list_does_not_assign_the_other_ingredients_role():
    assert ingredient_roles({'answer': '병풀추출물, 세라마이드, 판테놀 성분이 함유된 보습제를 사용하세요.'}) == []
    assert ingredient_roles({'answer': '충분한 보습과 피부 탄력 개선 성분(예: 레티놀, 펩타이드)을 함께 사용하세요.'}) == []
    assert ingredient_roles({'answer': '레티놀 사용 시 충분한 보습으로 피부 장벽을 강화해주세요.'}) == []


def test_derivative_definition_is_not_the_parent_ingredients_efficacy():
    assert ingredient_roles({'answer': '알클록사는 알란토인의 유도체로, 피부 진정 및 소염 효과가 뛰어납니다.'}) == []
    assert ingredient_roles({'answer': '3-o-에틸아스코빅애씨드는 아스코빅애씨드의 안정화된 유도체로, 항산화 및 피부 보호에 도움을 줍니다.'}) == []


def test_like_an_ingredient_is_not_a_second_ingredient():
    text = '레티놀과 같은 탄력 개선 성분을 사용하는 것이 좋습니다.'
    assert source_rationale('레티놀', '모공', [text])
    assert source_rationale('나이아신아마이드', '붉어짐', ['피부 진정을 위해 나이아신아마이드와 아줄렌 성분을 추천합니다.']) is None


@pytest.mark.parametrize('text', [
    '판테놀의 보습으로 붉어짐을 완화할 수 있습니다.',
    '판테놀은 붉어짐 고민의 환경적 반응을 줄일 수 있습니다.',
    '나이아신아마이드는 피지를 조절하므로 여드름 예방을 위해 사용해야 합니다.',
])
def test_symptom_claim_is_not_established_by_a_moisturizer_or_sebum_mention(text):
    assert unsupported_roles(text, ['판테놀은 보습에 도움을 줍니다.', '나이아신아마이드는 피지 분비를 조절합니다.'])


def test_new_ingredient_claim_cannot_be_added_to_a_makeup_action(profile, guide_data):
    data = copy.deepcopy(guide_data)
    data['makeup_steps'][0]['method'] = '모공을 넓히는 성분을 쓰지 않고 컨실러를 퍼프로 소량 바르세요.'
    with pytest.raises(ValueError, match='성분 효능'):
        validate_guide(Guide.model_validate(data), refs(), profile)
