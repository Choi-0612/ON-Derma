import copy
import hashlib
import json

import pytest

from scripts import prepare_sft


def test_sft_uses_reviewed_guides_and_rejects_evaluation_cases(tmp_path, monkeypatch, profile, guide_data):
    monkeypatch.setattr(prepare_sft, 'ROOT', tmp_path)
    monkeypatch.setattr(prepare_sft.settings, 'processed_path', tmp_path / 'processed')
    (tmp_path / 'processed').mkdir()
    groups = {}
    for index in range(1000):
        group = f'source:{index}'
        bucket = int(hashlib.sha256(group.encode()).hexdigest()[:8], 16) % 10
        groups.setdefault(bucket, group)
    records, examples = [], []
    for bucket in (1, 2, 3):
        record_id = f'makeup:{bucket}'
        records.append({'record_id': record_id, 'dataset': 'makeup', 'source_group_id': groups[bucket], 'answer': '원본 답변', 'split': 'knowledge'})
        guide = copy.deepcopy(guide_data)
        guide['makeup_steps'][0]['evidence_ids'] = [record_id]
        guide['ingredient_candidates'] = []
        guide['care_goals'] = []
        examples.append({'record_id': record_id, 'profile': profile.model_dump(), 'guide': guide})
    knowledge = tmp_path / 'processed/knowledge.jsonl'
    knowledge.write_text('\n'.join(json.dumps(record) for record in records))
    reviewed = tmp_path / 'reviewed.json'
    reviewed.write_text(json.dumps(examples))
    prepare_sft.prepare(reviewed)
    manifest = json.loads((tmp_path / 'data/sft/manifest.json').read_text())
    for split in ('train', 'valid', 'test'):
        file = tmp_path / f'data/sft/{split}.jsonl'
        assert manifest['file_hashes'][split] == hashlib.sha256(file.read_bytes()).hexdigest()
        assert len(manifest['sources'][split]) == 1
        item = json.loads(file.read_text())
        target = json.loads(item['messages'][-1]['content'])
        assert target['makeup_steps'][0]['method'] == '퍼프로 얇게 두드립니다.'
        assert target['makeup_steps'][0]['evidence_ids'] == ['M1']
        assert '데일리' in target['profile_summary']
    examples[0]['reference_excerpt'] = '원본에 없는 내용'
    reviewed.write_text(json.dumps(examples))
    with pytest.raises(ValueError, match='그대로 발췌'):
        prepare_sft.prepare(reviewed)
    examples[0]['reference_excerpt'] = '원본'
    reviewed.write_text(json.dumps(examples))
    prepare_sft.prepare(reviewed)
    item = json.loads((tmp_path / 'data/sft/valid.jsonl').read_text())
    assert json.loads(item['messages'][1]['content'])['references']['makeup'][0]['answer'] == '원본'
    records[0]['answer'] = '원본 앞부분. 제외할 내용. 뒷부분.'
    examples[0].pop('reference_excerpt')
    examples[0]['reference_excerpts'] = ['원본 앞부분.', '뒷부분.']
    knowledge.write_text('\n'.join(json.dumps(record) for record in records))
    reviewed.write_text(json.dumps(examples))
    prepare_sft.prepare(reviewed, tmp_path / 'partial-sft')
    item = json.loads((tmp_path / 'partial-sft/valid.jsonl').read_text())
    assert json.loads(item['messages'][1]['content'])['references']['makeup'][0]['answer'] == '원본 앞부분.\n뒷부분.'
    examples[0]['reference_excerpts'].append('조작한 근거')
    reviewed.write_text(json.dumps(examples))
    with pytest.raises(ValueError, match='그대로 발췌'):
        prepare_sft.prepare(reviewed)
    examples[0]['reference_excerpts'].pop()
    reviewed.write_text(json.dumps(examples))
    records[0]['split'] = 'evaluation'
    knowledge.write_text('\n'.join(json.dumps(record) for record in records))
    with pytest.raises(ValueError):
        prepare_sft.prepare(reviewed)
