import json

import pytest

from ai.guide_contract import build_prompt, complete_partial
from backend.schemas import Profile
from scripts.prepare_linked_sft import source_profile, target_for
from scripts import train_lora
from tests.test_train_lora import Tokenizer, write_data


def makeup():
    return {'record_id': 'makeup:case', 'source_group_id': 'makeup:group', 'question': '퍼프를 사용합니다. 커버력을 높이는 방법은 무엇인가요?', 'answer': '파운데이션을 퍼프로 소량 두드려 얇게 바릅니다.', 'concern': '붉어짐', 'skin_type': '정상', 'makeup_purpose': '면접'}


def test_dataset_purpose_and_question_are_used_by_service_prompt():
    row = makeup()
    profile = source_profile(row)
    assert profile.makeup_purpose == '면접' and profile.skin_type == '중성'
    prompt = build_prompt(profile, {'makeup': [row], 'skincare': []})
    context = json.loads(prompt.messages[1]['content'].split('\n', 1)[1])
    assert '면접 메이크업' in context['question']
    assert '커버력을 높이는 방법' in context['question']
    assert 'question' not in context['references']['makeup'][0]
    assert prompt.refs['makeup'][0]['question'] == row['question']
    # Serialization is the actual saved questionnaire used by the service API.
    restored = Profile.model_validate(profile.model_dump())
    assert build_prompt(restored, {'makeup': [row], 'skincare': []}).messages == prompt.messages


def test_missing_component_has_no_empty_training_target():
    row = makeup(); profile = source_profile(row)
    prompt = build_prompt(profile, {'makeup': [row], 'skincare': []})
    target = target_for(profile, prompt, row['record_id'])
    assert set(target) == {'profile_summary', 'makeup_steps'}
    assert 'ingredient_candidates' not in target and 'care_goals' not in target
    completed = complete_partial(target, prompt.fields)
    assert completed['ingredient_candidates'] == []
    assert 'ingredient_candidates' not in target


def test_skincare_role_completes_makeup_case_and_name_only_does_not():
    row = makeup(); profile = source_profile(row)
    skin = {'record_id': 'skincare:role', 'question': '붉어짐 관리 방향', 'answer': '판테놀은 보습과 피부 장벽 관리에 고려합니다.'}
    prompt = build_prompt(profile, {'makeup': [row], 'skincare': [skin]})
    target = target_for(profile, prompt, row['record_id'])
    assert target['care_goals']
    assert target['ingredient_candidates'][0]['name'] == '판테놀'
    assert target['ingredient_candidates'][0]['evidence_ids'] == ['S1']
    assert '보습' in target['ingredient_candidates'][0]['reason'] and '붉어짐' in target['ingredient_candidates'][0]['reason']
    skin['answer'] = '판테놀 성분이 있습니다.'
    prompt = build_prompt(profile, {'makeup': [row], 'skincare': [skin]})
    assert 'ingredient_candidates' not in prompt.fields
    skin['answer'] = '새로운추출물은 피부 장벽 강화에 고려합니다.'
    prompt = build_prompt(profile, {'makeup': [row], 'skincare': [skin]})
    assert 'care_goals' in prompt.fields and 'ingredient_candidates' not in prompt.fields


def test_linked_support_group_cannot_leak_across_splits(tmp_path, guide_data):
    data = tmp_path / 'sft'
    manifest = write_data(data, guide_data)
    manifest['sources']['valid'][0]['support_groups'] = ['source:train']
    (data / 'manifest.json').write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match='원천 사례'):
        train_lora.audit_data(data, Tokenizer(), 1024)


def test_generic_makeup_action_is_completed_from_other_matching_product_source():
    own = makeup(); profile = source_profile(own)
    own['answer'] = '파운데이션을 소량씩 얇게 겹쳐 바릅니다.'
    other = dict(own, record_id='makeup:tool', answer='파운데이션을 퍼프로 가볍게 두드려 바릅니다.')
    prompt = build_prompt(profile, {'makeup': [own, other], 'skincare': []})
    target = target_for(profile, prompt, own['record_id'])
    assert {key for step in target['makeup_steps'] for key in step['evidence_ids']} == {'M1', 'M2'}
    assert target['makeup_steps'][0]['method'] == '파운데이션을 소량씩 얇게 겹쳐 발라주세요.'
    other['answer'] = '립스틱을 퍼프로 가볍게 두드려 바릅니다.'
    prompt = build_prompt(profile, {'makeup': [own, other], 'skincare': []})
    assert target_for(profile, prompt, own['record_id']) is None
