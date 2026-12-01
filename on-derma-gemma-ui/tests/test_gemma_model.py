import pytest

from ai.local_model import final_response, sampling_for_model


def test_gemma_uses_its_documented_sampling_without_qwen_penalty():
    assert sampling_for_model('models/gemma-4-12B-it-4bit') == {
        'temperature': 1.0, 'top_p': 0.95, 'top_k': 64,
        'presence_penalty': 0.0, 'presence_context_size': 128,
    }
    assert sampling_for_model('mlx-community/Qwen3-4B-4bit')['temperature'] == 0.7


def test_empty_gemma_protocol_is_removed_without_rewriting_json():
    raw = '{"answer":"원문 그대로", "extra":"<|channel>final\\n"}'
    assert final_response('<|channel>thought\n<channel|>' + raw, 'gemma-4') == raw
    assert final_response('<|channel>final\n' + raw, 'gemma-4') == raw
    assert final_response(raw, 'gemma-4') == raw
    assert final_response('<|channel>final\n' + raw, 'Qwen3') == '<|channel>final\n' + raw


def test_unexpected_thought_channel_is_not_accepted_as_json():
    with pytest.raises(ValueError, match='예기치 않은 채널'):
        final_response('<|channel>thought\nnonempty<channel|>{}', 'gemma-4')


def test_recorded_free_text_syntax_retry_and_singular_citations_are_recovered():
    import json
    from pathlib import Path
    from ai.generate import generate_guide
    from backend.schemas import Profile
    fixture = json.loads((Path(__file__).parent / 'fixtures/gemma-free-text-format.json').read_text())
    class Model:
        calls = 0
        last_metrics = {}
        def generate(self, messages, seed=42):
            if self.calls == 1:
                assert 'evidence_ids' in messages[-1]['content']
                assert '마지막 항목 뒤에 쉼표' in messages[-1]['content']
            raw = fixture['attempts'][self.calls]
            self.calls += 1
            return raw
    model = Model()
    guide = generate_guide(model, Profile.model_validate(fixture['profile']), fixture['refs'])
    assert model.calls == 2
    assert len(guide.makeup_steps) == 2
    assert all(step.evidence_ids == ['M2'] for step in guide.makeup_steps)
    assert model.last_metrics['guide_repairs']['evidence_field_aliases'] == 2


@pytest.mark.parametrize('fields', [
    {'evidence_id': 'unknown'},
    {'evidence_id': ['M1']},
    {'evidence_id': 'M1', 'evidence_ids': ['M2']},
])
def test_singular_citation_correction_rejects_unknown_or_ambiguous_sources(fields):
    from collections import Counter
    from ai.generate import normalize_evidence_fields
    with pytest.raises(ValueError):
        normalize_evidence_fields({'makeup_steps': [fields]}, {'M1', 'M2'}, Counter())


def test_singular_citation_key_still_requires_correct_dataset(profile, guide_data):
    import json
    from ai.generate import generate_guide
    from tests.test_generate import refs
    output = guide_data.copy()
    output['makeup_steps'] = [{'title': '베이스', 'method': '퍼프로 베이스를 얇게 바릅니다.', 'evidence_id': 'S1'}]
    class Model:
        def generate(self, *args, **kwargs):
            return json.dumps(output)
    with pytest.raises(ValueError):
        generate_guide(Model(), profile, refs())
