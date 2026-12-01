import copy
import json

import pytest

from ai.generate import generate_guide, validate_guide
from backend.schemas import Guide


def refs():
    return {'makeup': [{'record_id': 'makeup:test', 'question': '메이크업 질문', 'answer': '베이스를 퍼프로 소량 두드려 얇게 바릅니다.'}], 'skincare': [{'record_id': 'skincare:test', 'question': '성분 질문', 'answer': '판테놀은 보습과 피부 장벽 관리를 위해 고려합니다.'}]}


def test_unknown_evidence_and_unsupported_ingredient(guide_data):
    assert validate_guide(Guide.model_validate(guide_data), refs())
    bad = copy.deepcopy(guide_data)
    bad['makeup_steps'][0]['evidence_ids'] = ['makeup:missing']
    with pytest.raises(ValueError):
        validate_guide(Guide.model_validate(bad), refs())
    bad = copy.deepcopy(guide_data)
    bad['ingredient_candidates'][0]['name'] = '레티놀'
    with pytest.raises(ValueError):
        validate_guide(Guide.model_validate(bad), refs())


def test_known_wrong_source_is_blocked_even_if_stale_references_are_supplied(guide_data):
    references = refs()
    rejected = 'skincare:COT_RED_F_O40_08498'
    references['skincare'][0]['record_id'] = rejected
    guide = Guide.model_validate(guide_data)
    guide.ingredient_candidates[0].evidence_ids = [rejected]
    with pytest.raises(ValueError, match='출처 오류'):
        validate_guide(guide, references)


def test_retry_once_then_error(profile):
    class InvalidModel:
        calls = 0
        def generate(self, messages, seed=42):
            self.calls += 1
            return '{"wrong":"schema"}'
    model = InvalidModel()
    with pytest.raises(ValueError):
        generate_guide(model, profile, refs())
    assert model.calls == 2


def test_user_profile_does_not_inherit_case_age_or_other_tools(profile, guide_data):
    guide = Guide.model_validate(guide_data)
    guide.profile_summary = '20대 여성'
    valid = validate_guide(guide, refs(), profile)
    assert '20대' not in valid.profile_summary
    assert '데일리' in valid.profile_summary
    guide.makeup_steps[0].method = '브러시와 퍼프를 사용합니다.'
    with pytest.raises(ValueError):
        validate_guide(guide, refs(), profile)


@pytest.mark.parametrize('method', ['브러시로 바른 뒤 스펀지로 두드립니다.', '브러쉬로 바릅니다.', '붓으로 바릅니다.'])
def test_unselected_tool_synonyms_are_blocked(profile, guide_data, method):
    profile.tools = ['손']
    guide = Guide.model_validate(guide_data)
    guide.makeup_steps[0].method = '손으로 얇게 바릅니다. ' + method
    with pytest.raises(ValueError):
        validate_guide(guide, refs(), profile)


def test_skin_damage_is_not_mistaken_for_hand_application(profile, guide_data):
    profile.tools = ['손']
    guide = Guide.model_validate(guide_data)
    guide.makeup_steps[0].method = '피부 손상을 줄여 주세요.'
    with pytest.raises(ValueError):
        validate_guide(guide, refs(), profile)


def test_missing_tool_retry_highlights_actual_application_passage(profile, guide_data):
    profile.tools = ['브러시']
    references = refs()
    passage = '베이스를 브러시로 결 방향을 따라 얇게 바릅니다.'
    references['makeup'][0]['answer'] = '손으로 보습제를 흡수시킵니다. ' + passage
    output = copy.deepcopy(guide_data)
    output['makeup_steps'][0]['method'] = '손으로 보습제를 흡수시킵니다.'
    class Model:
        calls = 0
        def generate(self, messages, seed=42):
            self.calls += 1
            if self.calls == 2:
                assert passage in messages[-1]['content'] and 'M1' in messages[-1]['content']
                assert messages[-2]['role'] == 'assistant'
                assert json.loads(messages[-2]['content'])['makeup_steps'][0]['method'] == '손으로 보습제를 흡수시킵니다.'
                output['makeup_steps'][0]['method'] = passage + ' 브러시가 피부에 닿아서는 안 됩니다.'
            return json.dumps(output, ensure_ascii=False)
    model = Model()
    guide = generate_guide(model, profile, references)
    assert model.calls == 2 and guide.makeup_steps[0].method == passage
    assert any('원문 구절' in note for note in guide.limitations)


def test_limitations_do_not_expose_internal_fields(guide_data):
    guide = Guide.model_validate(guide_data)
    guide.ingredient_candidates = []
    guide.limitations = ['allowed_ingredients가 비어 있습니다.', '참고 자료의 적용 범위는 제한적입니다.']
    valid = validate_guide(guide, refs())
    assert all('allowed_ingredients' not in text for text in valid.limitations)
    assert '참고 자료의 적용 범위는 제한적입니다.' in valid.limitations
    assert any('성분 후보를 제시하지 못했습니다' in text for text in valid.limitations)


@pytest.mark.parametrize('step_count', [2, 10])
def test_tool_repair_uses_actual_passage_when_retry_omits_tool(profile, guide_data, step_count):
    profile.tools = ['브러시']
    references = refs()
    passage = '베이스를 브러시로 결 방향을 따라 얇게 바릅니다.'
    references['makeup'][0]['answer'] = passage
    output = copy.deepcopy(guide_data)
    output['makeup_steps'] = [{'title': '베이스', 'method': '얇게 펴 바릅니다.', 'evidence_ids': ['M1']} for _ in range(step_count)]
    class Model:
        calls = 0
        def generate(self, messages, seed=42):
            self.calls += 1
            return json.dumps(output)
    model = Model()
    guide = generate_guide(model, profile, references)
    assert model.calls == 2
    assert any(step.method == passage and step.evidence_ids == ['makeup:test'] for step in guide.makeup_steps)
    assert len(guide.makeup_steps) <= 10
    assert any('원문 구절' in note for note in guide.limitations)


def test_short_citations_resolve_to_real_records(profile, guide_data):
    output = copy.deepcopy(guide_data)
    output['makeup_steps'][0]['evidence_ids'] = ['M1']
    output['ingredient_candidates'][0]['evidence_ids'] = ['S1']
    class Model:
        def generate(self, messages, seed=42):
            return json.dumps(output)
    guide = generate_guide(Model(), profile, refs())
    assert guide.makeup_steps[0].evidence_ids == ['makeup:test']
    assert guide.ingredient_candidates[0].evidence_ids == ['skincare:test']
    output['makeup_steps'][0]['evidence_ids'] = ['S1']
    with pytest.raises(ValueError):
        generate_guide(Model(), profile, refs())


@pytest.mark.parametrize('reason', ['제시된 스킨케어 자료에 언급된 성분입니다.', '참고한 자료에서 확인한 성분이에요.', '판테놀의 보습 역할을 자료에서 설명합니다.'])
def test_ingredient_reason_requires_more_than_a_mention_and_connects_profile(profile, guide_data, reason):
    guide = Guide.model_validate(guide_data)
    guide.ingredient_candidates[0].reason = reason
    with pytest.raises(ValueError, match='성분 추천 이유'):
        validate_guide(guide, refs(), profile)


def test_generic_ingredient_reason_is_grounded_with_source_role_and_user_concern(profile, guide_data):
    output = copy.deepcopy(guide_data)
    output['ingredient_candidates'][0]['reason'] = '제시된 스킨케어 자료에 언급된 성분입니다.'
    class Model:
        calls = 0
        def generate(self, messages, seed=42):
            self.calls += 1
            context = json.loads(messages[1]['content'].split('\n', 1)[1])
            assert context['allowed_ingredients'][0]['supporting_passages'][0]['text'] == refs()['skincare'][0]['answer']
            assert context['output_example']['ingredient_candidates'][0]['name'] == '판테놀'
            assert '첫 문장에서 성분의 구체적인 역할' in messages[0]['content']
            assert "'붉어짐' 고민" in context['ingredient_reason_instruction']
            assert '문진에 없는 증상이나 화장 자극을 추측하지' in context['ingredient_reason_instruction']
            return json.dumps(output, ensure_ascii=False)
    model = Model()
    guide = generate_guide(model, profile, refs())
    assert model.calls == 1
    assert '붉어짐' in guide.ingredient_candidates[0].reason
    assert refs()['skincare'][0]['answer'] in guide.ingredient_candidates[0].reason


def test_role_of_another_product_is_not_attributed_to_candidate(profile, guide_data):
    references = refs()
    references['skincare'][0]['answer'] = '판테놀은 피부 장벽 관리에 고려합니다. 다른 보습제로 마무리합니다.'
    guide = Guide.model_validate(guide_data)
    with pytest.raises(ValueError, match="'보습' 역할"):
        validate_guide(guide, references, profile)
    guide.ingredient_candidates[0].reason = '붉어짐 고민에서 판테놀을 피부 장벽 관리 후보로 골랐어요.'
    assert validate_guide(guide, references, profile)


def test_generated_unsupported_role_is_replaced_with_actual_passage(profile, guide_data):
    references = refs()
    references['skincare'][0]['answer'] = '판테놀은 피부 장벽 관리에 고려합니다. 다른 보습제로 마무리합니다.'
    class Model:
        def generate(self, messages, seed=42):
            return json.dumps(guide_data)
    guide = generate_guide(Model(), profile, references)
    reason = guide.ingredient_candidates[0].reason
    assert '판테놀은 피부 장벽 관리에 고려합니다.' in reason
    assert '붉어짐' in reason and '보습' not in reason


def test_generated_reason_missing_concern_is_grounded_without_changing_ingredient(profile, guide_data):
    output = copy.deepcopy(guide_data)
    output['ingredient_candidates'][0]['reason'] = '판테놀은 피부 장벽 관리에 고려합니다.'
    class Model:
        def generate(self, messages, seed=42):
            return json.dumps(output)
    candidate = generate_guide(Model(), profile, refs()).ingredient_candidates[0]
    assert candidate.name == '판테놀' and candidate.evidence_ids == ['skincare:test']
    assert '붉어짐' in candidate.reason and refs()['skincare'][0]['answer'] in candidate.reason


@pytest.mark.parametrize('method', [
    '붉어짐 고민 · 복합성 · 데일리 · 퍼프 사용. 화장할 때의 불편함: 화장이 들떠요',
    '모공 확장 고민 · 복합성 · 데일리 · 손 사용. 자연스럽게 가리고 싶어요',
    '퍼프을 사용한 방법으로, 유분이 적은 플루이드 타입의 선크림과 세럼-파운데이션 사용. 화장할 때의 불편함: 화장이 들떠요',
])
def test_profile_echo_is_not_a_makeup_instruction(profile, guide_data, method):
    guide = Guide.model_validate(guide_data)
    guide.makeup_steps[0].method = method
    with pytest.raises(ValueError, match='문진 요약'):
        validate_guide(guide, refs(), profile)


def test_unselected_hand_is_blocked_even_when_selected_brush_is_mentioned(profile, guide_data):
    profile.tools = ['브러시']
    guide = Guide.model_validate(guide_data)
    guide.makeup_steps[0].method = '브러시로 파운데이션을 손가락으로 얇게 두드려 피부에 밀착시킵니다.'
    with pytest.raises(ValueError, match='선택하지 않은 손'):
        validate_guide(guide, refs(), profile)


def test_profile_label_with_actual_application_still_passes(profile, guide_data):
    guide = Guide.model_validate(guide_data)
    guide.makeup_steps[0].method = '화장할 때의 불편함: 화장이 들떠요. 퍼프로 파운데이션을 소량 두드려 얇게 바릅니다.'
    assert validate_guide(guide, refs(), profile)


def test_hand_conflict_retry_uses_selected_tool_passage(profile, guide_data):
    profile.tools = ['브러시']
    references = refs()
    passage = '컨실러를 브러시로 소량 두드려 발라줍니다.'
    references['makeup'][0]['answer'] = '브러시로 바르고 손끝으로 눌러줍니다. ' + passage
    output = copy.deepcopy(guide_data)
    output['makeup_steps'][0]['method'] = '브러시로 바른 뒤 손끝으로 눌러줍니다.'

    class Model:
        calls = 0

        def generate(self, messages, seed=42):
            self.calls += 1
            assert '손·손가락·손끝·손바닥은 선택되지 않았으므로' in messages[0]['content']
            if self.calls == 2:
                supplied = json.loads(messages[-1]['content'].split('해당 도구로 베이스·커버·마무리를 수행하는 단계를 적어도 하나 작성하고 그 구절의 근거 ID를 연결하세요. ')[1])
                assert supplied[0]['sentences'] == [passage]
                output['makeup_steps'][0]['method'] = passage
            return json.dumps(output, ensure_ascii=False)

    model = Model()
    result = generate_guide(model, profile, references)
    assert model.calls == 2
    assert result.makeup_steps[0].method == passage


def test_tool_repair_omits_incompatible_step_and_keeps_grounded_instruction(profile, guide_data):
    profile.tools = ['브러시']
    references = refs()
    passage = '컨실러를 브러시로 소량 두드려 발라줍니다.'
    references['makeup'][0]['answer'] = passage
    references['makeup'].append({'record_id': 'makeup:hand-only', 'question': '손 사용', 'answer': '손끝으로 파운데이션을 얇게 바릅니다.'})
    output = copy.deepcopy(guide_data)
    output['makeup_steps'][0]['method'] = '손끝으로 파운데이션을 얇게 바릅니다.'

    class Model:
        calls = 0

        def generate(self, messages, seed=42):
            self.calls += 1
            if self.calls == 2:
                output['makeup_steps'] = [
                    {'title': '컨실러', 'method': passage, 'evidence_ids': ['M1']},
                    {'title': '베이스', 'method': '손끝으로 얇게 바릅니다.', 'evidence_ids': ['M2']},
                ]
            return json.dumps(output, ensure_ascii=False)

    model = Model()
    result = generate_guide(model, profile, references)
    assert model.calls == 2
    assert len(result.makeup_steps) == 1
    assert result.makeup_steps[0].method == passage
    assert any('단계만 안내' in note for note in result.limitations)


def test_multiple_available_tools_allow_a_subset_but_block_other_tools(profile, guide_data):
    profile.tools = ['퍼프', '브러시']
    guide = Guide.model_validate(guide_data)
    assert validate_guide(guide, refs(), profile)
    guide.makeup_steps[0].method = '손으로 파운데이션을 얇게 펴 바릅니다.'
    with pytest.raises(ValueError):
        validate_guide(guide, refs(), profile)
