import copy
import json
import sys
from types import SimpleNamespace

import pytest

from ai.generate import generate_guide, parse_json, validate_guide
from ai.local_model import LocalModel, SAMPLING
from backend.schemas import Guide
from tests.test_generate import refs


def test_duplicate_json_keys_are_rejected_instead_of_losing_an_instruction():
    with pytest.raises(ValueError, match='중복'):
        parse_json('{"makeup_steps":[{"method":"컨실러", "method":"파우더"}]}')


@pytest.mark.parametrize('quote', [
    '자료는 ‘판테놀은 내가 쓴 설명을 반복해요’라고 말해요.',
    '자료는 ‘판테놀은 내가 쓴 설명을 반복해요.',
    '자료는 “실제로 없는 인용문”이라고 설명해요.',
    "자료는 '실제로 없는 인용문'이라고 설명해요.",
])
def test_fabricated_or_unclosed_quote_is_grounded_without_loosening_evidence(profile, guide_data, quote):
    data = copy.deepcopy(guide_data)
    data['ingredient_candidates'][0]['reason'] = '붉어짐 고민에서 판테놀의 보습 역할을 참고했어요. ' + quote
    with pytest.raises(ValueError, match='인용문'):
        validate_guide(Guide.model_validate(data), refs(), profile)

    class Model:
        def generate(self, messages, **kwargs):
            return json.dumps(data)

    candidate = generate_guide(Model(), profile, refs()).ingredient_candidates[0]
    assert refs()['skincare'][0]['answer'] in candidate.reason
    assert candidate.evidence_ids == ['skincare:test']
    assert '실제로 없는' not in candidate.reason and '내가 쓴' not in candidate.reason


def test_exact_duplicate_goal_is_collapsed_but_unsupported_role_is_rejected(profile, guide_data):
    data = copy.deepcopy(guide_data)
    data['care_goals'] *= 2

    class Model:
        def generate(self, messages, **kwargs):
            return json.dumps(data)

    assert generate_guide(Model(), profile, refs()).care_goals == ['보습 고려']
    data['care_goals'] = ['피지 조절']
    with pytest.raises(ValueError, match='관리 목표'):
        validate_guide(Guide.model_validate(data), refs(), profile)


def test_repeated_explanation_is_grounded_and_repair_is_visible(profile, guide_data):
    data = copy.deepcopy(guide_data)
    data['care_goals'] = ['판테놀']
    data['ingredient_candidates'][0]['reason'] = '붉어짐 고민에서 보습·' + '보습·' * 30

    class Model:
        last_metrics = {}
        def generate(self, messages, **kwargs):
            return json.dumps(data)

    model = Model()
    guide = generate_guide(model, profile, refs())
    assert guide.care_goals == ['보습', '장벽 관리']
    assert refs()['skincare'][0]['answer'] in guide.ingredient_candidates[0].reason
    assert model.last_metrics['guide_repairs']['ingredient_explanations'] == 1
    assert model.last_metrics['guide_repairs']['care_goals'] == 1


def test_local_sampler_passes_repeat_control_and_records_actual_parameters(monkeypatch):
    calls = {}
    core = SimpleNamespace(random=SimpleNamespace(seed=lambda seed: calls.update(seed=seed)), get_peak_memory=lambda: 123,
                           reset_peak_memory=lambda: calls.update(peak_reset=True))
    def sample(**kwargs):
        calls['sampler'] = kwargs
        return 'sampler'
    def processors(**kwargs):
        calls['processors'] = kwargs
        return ['presence-control']
    def generate(*args, **kwargs):
        calls['generate'] = kwargs
        return '{}'
    monkeypatch.setitem(sys.modules, 'mlx.core', core)
    monkeypatch.setitem(sys.modules, 'mlx_lm', SimpleNamespace(generate=generate))
    monkeypatch.setitem(sys.modules, 'mlx_lm.sample_utils', SimpleNamespace(make_sampler=sample, make_logits_processors=processors))
    model = LocalModel.__new__(LocalModel)
    model.model, model.active_model = object(), 'test-model'
    model.tokenizer = SimpleNamespace(apply_chat_template=lambda *a, **k: 'prompt', encode=lambda text, **kwargs: list(text))
    assert model.generate([{'role': 'user', 'content': 'test'}]) == '{}'
    assert calls['sampler']['temp'] == SAMPLING['temperature']
    assert calls['processors']['presence_penalty'] == SAMPLING['presence_penalty']
    assert calls['generate']['logits_processors'] == ['presence-control']
    assert model.last_metrics['sampling'] == SAMPLING
    assert calls['peak_reset'] is True
    assert model.last_metrics['input_tokens'] == 6
