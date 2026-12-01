import json

from scripts import evaluate


def test_resumed_evaluation_skips_saved_cases_and_writes_separate_output(tmp_path, monkeypatch):
    calls = []

    class Pipeline:
        def __init__(self, factory):
            pass

        def run(self, profile):
            calls.append(profile.primary_concern)
            return {'guide': {}, 'products': []}

    monkeypatch.setattr(evaluate, 'Pipeline', Pipeline)
    monkeypatch.setattr(evaluate.settings, 'storage_path', tmp_path)
    saved = tmp_path / 'final.partial.jsonl'
    saved.write_bytes(b'previous results must remain untouched\n')
    before = saved.read_bytes()
    output = tmp_path / 'final.remaining.jsonl'
    evaluate.run(3, output=output, skip=1)
    rows = [json.loads(line) for line in output.read_text().splitlines()]
    assert [row['case_id'] for row in rows] == ['case-02', 'case-03']
    assert calls == ['여드름', '붉어짐']
    assert all(row['status'] == 'completed' for row in rows)
    assert saved.read_bytes() == before
    assert json.loads(output.with_suffix('.summary.json').read_text())['count'] == 2
