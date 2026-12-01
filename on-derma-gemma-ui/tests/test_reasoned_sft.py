import copy
import hashlib
import json

import pytest

from ai.guide_contract import build_prompt
from scripts.prepare_linked_sft import source_profile, target_for
from scripts.prepare_reasoned_sft import apply_reasons, check_reason, prepare, task_for
from tests.test_linked_sft import makeup


def example():
    row = makeup(); profile = source_profile(row)
    skin = {'record_id': 'skincare:a', 'question': '관리 방향', 'answer': '판테놀은 보습과 피부 장벽 관리에 고려합니다.'}
    prompt = build_prompt(profile, {'makeup': [row], 'skincare': [skin]})
    target = target_for(profile, prompt, row['record_id'])
    result = {'messages': prompt.messages + [{'role': 'assistant', 'content': json.dumps(target, ensure_ascii=False)}], 'task_fields': prompt.fields}
    return result, profile, prompt.allowed[0]


def test_failed_rationale_does_not_remove_useful_makeup_or_train_an_empty_answer():
    row, profile, candidate = example(); key, _ = task_for('train', profile, candidate)
    result = apply_reasons(row, [key], {key: {'status': 'rejected'}}, profile)
    ctx = json.loads(result['messages'][1]['content'].split('\n', 1)[1])
    target = json.loads(result['messages'][-1]['content'])
    assert target['makeup_steps'] == json.loads(row['messages'][-1]['content'])['makeup_steps']
    assert target['care_goals']
    assert 'ingredient_candidates' not in target
    assert result['task_fields'] == ctx['output_fields']
    assert 'ingredient_candidates' in row['task_fields']


def test_reason_cache_keeps_splits_separate_and_rejects_unrelated_roles():
    _, profile, candidate = example()
    key, task = task_for('train', profile, candidate)
    assert key != task_for('test', profile, candidate)[0]
    with pytest.raises(ValueError, match='역할'):
        check_reason('판테놀은 피지 조절 역할이 있어 붉어짐 고민의 관리 후보로 참고할 수 있어요.', task)
    with pytest.raises(ValueError):
        check_reason('판테놀은 자료에 제시된 보습 역할을 기준으로 붉어짐 관리 후보로 골랐어요.', task)


def test_reason_preparation_resumes_probe_cache_and_preserves_all_splits(tmp_path, monkeypatch):
    from ai import local_model
    from transformers import AutoTokenizer
    source, output = tmp_path / 'draft', tmp_path / 'sft';source.mkdir()
    row, profile, _ = example()
    manifest = {'sources': {}, 'file_hashes': {}};lineage = []
    for split in ('train', 'valid', 'test'):
        path = source / f'{split}.jsonl';path.write_text(json.dumps(row, ensure_ascii=False) + '\n')
        record_id = 'makeup:' + split
        manifest['sources'][split] = [{'record_id': record_id, 'source_group_id': split}]
        manifest['file_hashes'][split] = hashlib.sha256(path.read_bytes()).hexdigest()
        lineage.append({'record_id': record_id, 'profile': profile.model_dump()})
    (source / 'manifest.json').write_text(json.dumps(manifest))
    (source / 'lineage.jsonl').write_text('\n'.join(json.dumps(r) for r in lineage))
    (source / 'report.json').write_text('{}')

    class Model:
        calls = 0
        def generate(self, messages, **kwargs):
            Model.calls += 1
            return '판테놀은 보습과 피부 장벽 관리 역할을 통해 붉어짐 고민의 관리 방향을 검토할 때 참고할 수 있어요.'

    class Tokenizer:
        def apply_chat_template(self, messages, **kwargs):
            return list(range(100))

    monkeypatch.setattr(local_model, 'LocalModel', Model)
    monkeypatch.setattr(AutoTokenizer, 'from_pretrained', lambda *a, **k: Tokenizer())
    prepare(source, output, limit=1)
    assert Model.calls == 1 and not (output / 'train.jsonl').exists()
    prepare(source, output)
    assert Model.calls == 3
    report = json.loads((output / 'report.json').read_text())
    assert report['splits'] == {'train': 1, 'valid': 1, 'test': 1}
    assert report['counts']['retained_ingredient_candidates'] == 3
    assert json.loads((output / 'manifest.json').read_text())['sources'] == manifest['sources']
