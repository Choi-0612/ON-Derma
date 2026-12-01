import json
import hashlib

import pytest

from scripts.run_lora_job import metrics
from scripts import run_lora_job


def test_comparison_metrics_are_explicit_proxies_and_include_failures(tmp_path):
    output = tmp_path / 'results.jsonl'
    success = {'status': 'completed', 'seconds': 10, 'profile': {'tools': ['손']}, 'result': {
        'guide': {'makeup_steps': [{'method': '파운데이션을 손끝으로 소량 두드려 바르세요.'}, {'method': '브러시를 사용하세요.'}], 'ingredient_candidates': [{'name': '판테놀'}]}, 'products': [{'id': 'fixture'}]}}
    output.write_text(json.dumps(success, ensure_ascii=False) + '\n' + json.dumps({'status': 'failed', 'seconds': 20}) + '\n')
    result = metrics(output)
    assert result['completed'] == result['failed'] == 1
    assert result['wrong_tool_steps'] == 1 and result['concrete_step_ratio'] == 0.5
    assert result['cases_with_ingredients'] == result['cases_with_products'] == 1
    assert result['median_seconds'] == 15
    assert 'factual_errors' not in result


@pytest.mark.parametrize('changed_weights', [False, True])
@pytest.mark.parametrize('repair_probes', [False, True])
def test_comparison_only_never_starts_training_or_overwrites_weights(tmp_path, monkeypatch, changed_weights, repair_probes):
    from backend.config import settings
    root = tmp_path
    job, data, adapter = (root / name for name in ('job', 'data', 'adapter'))
    for path in (job, data, adapter, root / 'ai'):
        path.mkdir()
    weights = b'saved final weights'
    (adapter / 'adapters.safetensors').write_bytes(weights)
    (job / 'test-summary.json').write_text(json.dumps({'test_completed': 452, 'test_examples': 452,
        'final_adapter_sha256': hashlib.sha256(b'changed' if changed_weights else weights).hexdigest()}))
    (job / 'prompt-smoke.catalog.json').write_text('[]')
    manifest = {'sources': {'train': [1], 'valid': [2], 'test': [3]}}
    for file, key in [('guide_contract.py', 'contract_sha256'), ('source_parts.py', 'source_parts_sha256')]:
        (root / 'ai' / file).write_text('frozen code')
        manifest[key] = hashlib.sha256(b'frozen code').hexdigest()
    (data / 'manifest.json').write_text(json.dumps(manifest))
    config = root / 'config.yaml'
    config.write_text(f'adapter_path: {adapter}\ndata: {data}\niters: 3653\nbatch_size: 1\n')
    monkeypatch.setattr(run_lora_job, 'ROOT', root)
    monkeypatch.setattr(settings, 'storage_path', root / 'storage')
    calls = []

    class Process:
        pid = 123

        def __init__(self, args, **kwargs):
            calls.append(args)
            if 'scripts.evaluate' in args:
                output = args[args.index('--output') + 1]
                from pathlib import Path
                Path(output).write_text(json.dumps({'status': 'failed', 'seconds': 1}) + '\n')
            if 'scripts.check_evaluation' in args:
                reports = root / 'data/reports'
                reports.mkdir(parents=True, exist_ok=True)
                (reports / 'evaluation-acceptance.json').write_text('{}')

        def wait(self, timeout):
            return 0

    monkeypatch.setattr(run_lora_job.subprocess, 'Popen', Process)
    run_lora_job.run(job, None, config, 1, comparison_only=True, repair_fixtures=root / 'fixtures.jsonl' if repair_probes else None)
    state = json.loads((job / 'status.json').read_text())
    assert (adapter / 'adapters.safetensors').read_bytes() == weights
    if changed_weights:
        assert state['status'] == 'failed' and not calls
    else:
        assert state['status'] == 'awaiting_review'
        assert [args for args in calls if 'scripts.train_lora' in args][0][-1] == '--dry-run'
        assert len([args for args in calls if 'scripts.train_lora' in args]) == 1
        assert len([args for args in calls if 'scripts.evaluate' in args]) == 2
        probes = [args for args in calls if 'scripts.evaluate_repairs' in args]
        assert len(probes) == (2 if repair_probes else 0)
        if probes:
            assert '--adapter' not in probes[0] and '--adapter' in probes[1]
