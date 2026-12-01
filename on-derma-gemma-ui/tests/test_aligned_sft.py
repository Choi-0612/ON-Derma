import copy
from collections import Counter, defaultdict

import pytest

from ai.generate import validate_guide
from ai.guide_contract import build_prompt, ingredient_roles
from ai.source_parts import fragments
from backend.schemas import Guide
from scripts.prepare_linked_sft import partial_profile, source_profile, target_for
from tests.test_linked_sft import makeup
from tests.test_generate import refs


def test_unusable_reference_never_falls_back_to_personal_biography():
    own = makeup(); profile = source_profile(own)
    invalid = dict(own, record_id='makeup:biography', answer='50대 이상 남성으로 거주하며 중간 갈색 피부 톤입니다. 겨울철 표면 수분이 감소합니다.')
    prompt = build_prompt(profile, {'makeup': [invalid, own], 'skincare': []})
    assert [r['record_id'] for r in prompt.refs['makeup']] == [own['record_id']]
    assert '50대' not in str(prompt.messages) and '남성' not in str(prompt.messages)


def test_removal_is_not_application_but_other_useful_sentences_survive():
    answer = '눈가는 손끝으로 녹인 후 부드럽게 걷어내세요. 세안 후 물기를 가볍게 눌러 제거해 베이스가 두껍지 않게 올라가도록 합니다. 컨실러를 손끝으로 소량 두드려 얇게 바릅니다.'
    parts = fragments(answer, Counter())
    assert parts == ['컨실러를 손끝으로 소량 두드려 얇게 바릅니다.']


def test_role_of_following_moisturizer_is_not_role_of_salicylic_acid():
    row = {'answer': '저녁 세안 후 살리실산 제품을 주 2회 사용하고, 논코메도제닉 보습제로 마무리합니다.'}
    assert ingredient_roles(row) == []
    row['answer'] = '살리실산은 각질 제거에 고려합니다. 보습제로 마무리합니다.'
    roles = ingredient_roles(row)
    assert len(roles) == 1 and roles[0]['roles'] == ['각질 제거']
    assert '보습' not in roles[0]['passage']


def test_korean_particles_do_not_hide_explicit_ingredient_roles():
    roles = ingredient_roles({'answer': '나이아신아마이드는 피지 분비를 조절하고 피부 장벽을 강화합니다.'})
    assert roles[0]['roles'] == ['피지 조절', '장벽 강화']


def test_two_skincare_sources_are_merged_into_one_ingredient_target():
    own = makeup(); profile = source_profile(own)
    skin = [{'record_id': 'skincare:a', 'question': '관리 방향', 'answer': '판테놀은 보습에 고려합니다.'},
            {'record_id': 'skincare:b', 'question': '다른 관리 방향', 'answer': '판테놀은 피부 장벽 관리에 고려합니다.'}]
    prompt = build_prompt(profile, {'makeup': [own], 'skincare': skin})
    target = target_for(profile, prompt, own['record_id'])
    assert len(target['ingredient_candidates']) == 1
    candidate = target['ingredient_candidates'][0]
    assert candidate['evidence_ids'] == ['S1', 'S2']
    assert '보습' in candidate['reason'] and '장벽' in candidate['reason']
    assert '‘' not in candidate['reason'] and '후보로 골랐' not in candidate['reason']


def test_requested_product_controls_selection_not_source_position():
    own = makeup(); profile = source_profile(own)
    own['answer'] = '블러셔를 퍼프로 소량 두드려 얇게 바릅니다. 컨실러를 퍼프로 소량 두드려 경계를 정리합니다.'
    profile.makeup_discomfort = '컨실러로 자연스럽게 가리고 싶어요'
    prompt = build_prompt(profile, {'makeup': [own], 'skincare': []})
    target = target_for(profile, prompt, own['record_id'])
    assert '컨실러' in target['makeup_steps'][0]['method']


def test_mismatched_original_question_can_keep_supported_partial_instruction():
    own = makeup(); own['question'] = '브러시로 립 메이크업을 합니다. 립스틱 사용법이 궁금합니다.'
    profile = partial_profile(own, defaultdict(list))
    assert profile.tools == ['퍼프']
    assert '파운데이션' in profile.makeup_discomfort and '립스틱' not in profile.makeup_discomfort
    prompt = build_prompt(profile, {'makeup': [own], 'skincare': []})
    assert target_for(profile, prompt, own['record_id'])['makeup_steps']


def test_guarantee_is_removed_without_losing_the_application_clause():
    parts = fragments('파우더를 퍼프에 소량 묻혀 가볍게 눌러주면 메이크업이 하루 종일 유지됩니다.', Counter())
    assert len(parts) == 1 and '눌러주세요' in parts[0] and '하루' not in parts[0]


@pytest.mark.parametrize('method', ['50대 이상 남성으로 홍조 피부를 가지셨군요.', '손끝으로 녹인 후 부드럽게 걷어내세요.', '겨울철 표면 수분이 쉽게 감소합니다.'])
def test_personal_removal_and_non_action_outputs_are_rejected(profile, guide_data, method):
    data = copy.deepcopy(guide_data); data['makeup_steps'][0]['method'] = method
    with pytest.raises(ValueError):
        validate_guide(Guide.model_validate(data), refs(), profile)


def test_duplicate_ingredient_and_wrong_product_title_are_rejected(profile, guide_data):
    data = copy.deepcopy(guide_data); data['ingredient_candidates'] *= 2
    with pytest.raises(ValueError, match='중복'):
        validate_guide(Guide.model_validate(data), refs(), profile)
    data = copy.deepcopy(guide_data); data['makeup_steps'][0].update(title='파우더 사용', method='파운데이션을 퍼프로 소량 얇게 바릅니다.')
    with pytest.raises(ValueError, match='제품'):
        validate_guide(Guide.model_validate(data), refs(), profile)
