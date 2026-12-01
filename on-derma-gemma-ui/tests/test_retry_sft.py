import json

import pytest

from ai.guide_contract import build_prompt
from scripts.prepare_retry_sft import repair_example
from tests.test_generate import refs


def source_example(profile, guide_data):
    prompt = build_prompt(profile, refs())
    target = json.loads(json.dumps(guide_data))
    target.pop('limitations')
    target['makeup_steps'][0]['evidence_ids'] = ['M1']
    target['ingredient_candidates'][0]['evidence_ids'] = ['S1']
    return {'messages': [*prompt.messages, {'role': 'assistant', 'content': json.dumps(target, ensure_ascii=False)}],
            'task_fields': prompt.fields}


@pytest.mark.parametrize('kind', ['citation', 'unknown_ingredient', 'duplicate_ingredient'])
def test_repair_history_is_invalid_but_final_supervised_target_is_original(profile, guide_data, kind):
    original = source_example(profile, guide_data)
    before = json.dumps(original, ensure_ascii=False)
    repaired = repair_example(original, profile, kind)
    assert json.dumps(original, ensure_ascii=False) == before
    assert repaired['messages'][:2] == original['messages'][:2]
    assert repaired['messages'][-1] == original['messages'][-1]
    assert len(repaired['messages']) == 5
    assert repaired['messages'][2] != repaired['messages'][-1]
    assert '이전 출력 검증 오류' in repaired['messages'][3]['content']
    assert repaired['task_fields'] == original['task_fields']


def test_partial_case_does_not_get_empty_or_fake_ingredient_targets(profile, guide_data):
    example = source_example(profile, guide_data)
    target = json.loads(example['messages'][-1]['content'])
    del target['ingredient_candidates']
    example['task_fields'].remove('ingredient_candidates')
    example['messages'][-1]['content'] = json.dumps(target, ensure_ascii=False)
    assert repair_example(example, profile, 'unknown_ingredient') is None


def test_repair_preflight_rejects_changed_runtime_correction_contract(tmp_path, guide_data):
    from scripts.train_lora import audit_data
    from tests.test_train_lora import Tokenizer, write_data
    data = tmp_path / 'sft'
    manifest = write_data(data, guide_data)
    manifest['generation_sha256'] = 'stale'
    (data / 'manifest.json').write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match='재시도 코드'):
        audit_data(data, Tokenizer(), 1024)


def test_repair_probe_does_not_rescue_wrong_citations_or_delete_required_candidates(profile, guide_data):
    from scripts.evaluate_repairs import check_response
    example = source_example(profile, guide_data)
    fixture = {'messages': example['messages'][:2], 'profile': profile.model_dump(),
               'refs': refs(), 'required_ingredients': ['panthenol']}
    raw = example['messages'][-1]['content']
    assert check_response(raw, fixture).makeup_steps[0].evidence_ids == ['makeup:test']
    bad = json.loads(raw)
    bad['makeup_steps'][0]['evidence_ids'] = ['M2']
    with pytest.raises(ValueError):
        check_response(json.dumps(bad), fixture)
    bad = json.loads(raw)
    bad['ingredient_candidates'] = []
    with pytest.raises(ValueError, match='삭제'):
        check_response(json.dumps(bad), fixture)
