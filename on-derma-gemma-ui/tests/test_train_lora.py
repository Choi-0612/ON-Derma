import copy
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

from scripts import train_lora


class Tokenizer:
    # Deterministic token counts for preflight failure tests; not a trained model.
    def apply_chat_template(self, messages, **kwargs):
        return list(range(sum(len(item['content']) for item in messages)))


def write_data(path, guide_data):
    path.mkdir(parents=True)
    manifest = {'sources': {}, 'file_hashes': {}}
    for split in ('train', 'valid', 'test'):
        guide = copy.deepcopy(guide_data)
        guide['profile_summary'] = split
        messages = [{'role': 'user', 'content': f'{split} 문진'}, {'role': 'assistant', 'content': json.dumps(guide, ensure_ascii=False)}]
        file = path / f'{split}.jsonl'
        file.write_text(json.dumps({'messages': messages}, ensure_ascii=False) + '\n')
        manifest['sources'][split] = [{'record_id': f'makeup:{split}', 'source_group_id': f'source:{split}'}]
        manifest['file_hashes'][split] = hashlib.sha256(file.read_bytes()).hexdigest()
    (path / 'manifest.json').write_text(json.dumps(manifest))
    return manifest


def test_preflight_checks_manifest_leakage_and_length(tmp_path, guide_data):
    data = tmp_path / 'sft'
    manifest = write_data(data, guide_data)
    stats = train_lora.audit_data(data, Tokenizer(), 1024)
    assert stats['train']['examples'] == 1 and stats['test']['min_target_tokens'] > 0
    with pytest.raises(ValueError, match='토큰'):
        train_lora.audit_data(data, Tokenizer(), 10)
    manifest['sources']['test'][0]['source_group_id'] = 'source:train'
    (data / 'manifest.json').write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match='원천 사례'):
        train_lora.audit_data(data, Tokenizer(), 1024)
    manifest['sources']['test'][0]['source_group_id'] = 'source:test'
    (data / 'manifest.json').write_text(json.dumps(manifest))
    with (data / 'train.jsonl').open('a') as file:
        file.write('\n')
    with pytest.raises(ValueError, match='변경'):
        train_lora.audit_data(data, Tokenizer(), 1024)


def test_preflight_rejects_identical_conversations(tmp_path, guide_data):
    data = tmp_path / 'sft'
    manifest = write_data(data, guide_data)
    content = (data / 'train.jsonl').read_bytes()
    (data / 'valid.jsonl').write_bytes(content)
    manifest['file_hashes']['valid'] = hashlib.sha256(content).hexdigest()
    (data / 'manifest.json').write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match='같은 대화'):
        train_lora.audit_data(data, Tokenizer(), 1024)


def test_dry_run_and_mlx_command_without_training(tmp_path, monkeypatch, guide_data):
    from transformers import AutoTokenizer
    config = yaml.safe_load((Path(train_lora.__file__).parents[1] / 'configs/lora-makeup.yaml').read_text())
    data = tmp_path / 'sft'
    write_data(data, guide_data)
    config.update(data=str(data), adapter_path=str(tmp_path / 'adapter'))
    file = tmp_path / 'config.yaml'
    file.write_text(yaml.safe_dump(config))
    monkeypatch.setattr(train_lora, 'ROOT', tmp_path)
    monkeypatch.setattr(AutoTokenizer, 'from_pretrained', lambda *args, **kwargs: Tokenizer())
    calls = []
    monkeypatch.setattr(train_lora.subprocess, 'run', lambda *args, **kwargs: calls.append((args, kwargs)))
    args = SimpleNamespace(config=str(file), data=None, adapter_path=None, dry_run=True, resume=None, test_only=False)
    train_lora.run(args)
    assert not calls and not (tmp_path / 'adapter').exists()
    report = json.loads((tmp_path / 'data/reports/lora-preflight.json').read_text())
    assert report['mode'] == 'preflight'
    monkeypatch.setattr(train_lora.sys, 'platform', 'darwin')
    monkeypatch.setattr(train_lora.platform, 'machine', lambda: 'arm64')
    args.dry_run = False
    train_lora.run(args)
    assert calls[0][0][0][1:] == ['-m', 'mlx_lm', 'lora', '--config', str(data / 'lora.yaml')]
    assert calls[0][1] == {'check': True}
    (tmp_path / 'adapter').mkdir()
    (tmp_path / 'adapter/adapters.safetensors').write_bytes(b'test fixture, not weights')
    with pytest.raises(ValueError, match='기존 어댑터'):
        train_lora.run(args)
    saved = copy.deepcopy(config)
    saved['num_layers'] = 8
    (tmp_path / 'adapter/adapter_config.json').write_text(json.dumps(saved))
    args.test_only = True
    with pytest.raises(ValueError, match='설정'):
        train_lora.run(args)
    args.test_only = False
    args.resume = str(tmp_path / 'adapter/adapters.safetensors')
    with pytest.raises(ValueError, match='설정'):
        train_lora.run(args)
