import hashlib
import json
import zipfile

import pytest

from scripts.data import normalize_record, raw_records, concern_name


def test_zip_labels_use_record_not_folder_and_ignore_cot(tmp_path):
    row = {'info': {'id': '1', 'source_survey_id': '2', 'target_concern': '미백(기미)', 'question': '질문', 'answer': '답변', 'evidence_sources': ['DOI:10.xxxx/xxxxx']}, 'meta': {'skin_type': '복합성'}, 'chain_of_thought': [{'content': '사용자에게 노출 금지'}]}
    path = tmp_path / 'VL_모공.zip'
    with zipfile.ZipFile(path, 'w') as z:
        z.writestr('sample.jsonl', json.dumps(row) + '\n{bad}\n')
    values = list(raw_records('skincare', tmp_path))
    normalized = normalize_record('skincare', values[0][1], values[0][0])
    assert normalized['concern'] == '색소침착'
    assert normalized['quality_status'] == 'needs_review'
    assert normalized['source_group_id'] == 'skincare:2'
    assert 'chain_of_thought' not in normalized
    assert values[1][2]


def test_empty_answer_rejected():
    with pytest.raises(ValueError):
        normalize_record('makeup', {'Data_info': {'SEQ': 'A_1'}, 'Annotation_info': {'User Question': 'Q', 'Makeup Response': ''}}, 'sample')


def test_makeup_group_shared():
    data = {'Data_info': {'SEQ': 'A012_08_QA1'}, 'Human_info': {'Skin Problem Type': '홍조 피부'}, 'Annotation_info': {'User Question': 'Q', 'Makeup Response': 'A'}}
    first = normalize_record('makeup', data, 'sample')
    data['Data_info']['SEQ'] = 'A012_08_QA2'
    second = normalize_record('makeup', data, 'sample')
    assert first['source_group_id'] == second['source_group_id']
    assert first['concern'] == '붉어짐'


def test_known_wrong_sources_remain_excluded_after_data_preparation(tmp_path, monkeypatch):
    from scripts import data
    monkeypatch.setattr(data.settings, 'processed_path', tmp_path / 'processed')
    monkeypatch.setattr(data, 'ROOT', tmp_path)
    monkeypatch.setattr(data, 'dataset_root', lambda kind: tmp_path)
    raw = {'info': {'id': 'COT_RED_F_O40_08498', 'source_survey_id': 'source-1', 'target_concern': '홍조', 'question': '질문', 'answer': '판테놀을 추천합니다.', 'evidence_sources': ['DOI:10.1111/jocd.13309']}, 'meta': {'skin_type': '복합성'}}
    monkeypatch.setattr(data, 'raw_records', lambda kind, root: iter([('sample', raw, None)]) if kind == 'skincare' else iter([]))
    approved = tmp_path / 'approved.json'
    approved.write_text(json.dumps(['skincare:COT_RED_F_O40_08498']))
    data.prepare(reviewed_ids=approved)
    rows = [json.loads(line) for split in ('knowledge', 'heldout') for line in (tmp_path / f'processed/{split}.jsonl').read_text().splitlines()]
    assert len(rows) == 1
    assert rows[0]['quality_status'] == 'needs_review'
    assert '불일치' in rows[0]['quality_reason']


def test_skincare_reads_loose_training_and_archived_validation_jsonl(tmp_path):
    def record(key):
        return {'info': {'id': key, 'target_concern': '홍조', 'question': '질문', 'answer': '판테놀을 고려합니다.', 'evidence_sources': ['DOI:10.1000/test']}}
    training = tmp_path / 'Training' / 'nested'
    training.mkdir(parents=True)
    (training / 'training.jsonl').write_text('\ufeff' + json.dumps(record('train')) + '\n\n{bad}\n', encoding='utf-8')
    with zipfile.ZipFile(tmp_path / 'validation.zip', 'w') as archive:
        archive.writestr('nested/validation.jsonl', json.dumps(record('valid')))
    rows = list(raw_records('skincare', tmp_path))
    assert {data['info']['id'] for _, data, error in rows if not error} == {'train', 'valid'}
    assert len([error for _, _, error in rows if error]) == 1
    assert any('training.jsonl:1' in origin for origin, _, _ in rows)
    assert any('validation.zip!nested/validation.jsonl:1' in origin for origin, _, _ in rows)


def test_mixed_skincare_files_deduplicate_and_keep_source_groups_in_one_split(tmp_path, monkeypatch):
    from scripts import data
    monkeypatch.setattr(data.settings, 'processed_path', tmp_path / 'processed')
    monkeypatch.setattr(data, 'ROOT', tmp_path)
    monkeypatch.setattr(data, 'dataset_root', lambda kind: tmp_path)
    first = {'info': {'id': 'train', 'source_survey_id': 'shared', 'target_concern': '모공', 'question': '질문', 'answer': '나이아신아마이드를 고려합니다.', 'evidence_sources': ['DOI:10.1000/test']}}
    second = {'info': first['info'] | {'id': 'valid', 'answer': '살리실산을 고려합니다.'}}
    (tmp_path / 'training.jsonl').write_text(json.dumps(first))
    with zipfile.ZipFile(tmp_path / 'validation.zip', 'w') as archive:
        archive.writestr('records.jsonl', '\n'.join(json.dumps(row) for row in [first, second]))
    data.prepare()
    records = [json.loads(line) for filename in ['knowledge.jsonl', 'heldout.jsonl'] for line in (tmp_path / 'processed' / filename).read_text().splitlines() if json.loads(line)['dataset'] == 'skincare']
    assert {r['record_id'] for r in records} == {'skincare:train', 'skincare:valid'}
    assert len({r['split'] for r in records}) == 1
    assert json.loads((tmp_path / 'data/reports/audit.json').read_text())['datasets']['skincare']['counts']['duplicate'] == 1
