"""Replay identical real correction requests without semantic server repairs."""
import argparse
import hashlib
import json
from pathlib import Path
import time

from ai.generate import parse_json, validate_guide
from ai.guide_contract import complete_partial
from ai.ingredients import canonical
from ai.local_model import LocalModel, SAMPLING
from backend.config import ROOT, settings
from backend.schemas import Guide, Profile


def check_response(raw, fixture):
    context = json.loads(fixture['messages'][1]['content'].split('\n', 1)[1])
    guide = Guide.model_validate(complete_partial(parse_json(raw), context['output_fields']))
    aliases = {short['record_id']: actual['record_id']
               for kind, rows in context['references'].items()
               for short, actual in zip(rows, fixture['refs'][kind], strict=True)}
    for item in [*guide.makeup_steps, *guide.ingredient_candidates]:
        item.evidence_ids = [aliases.get(key, key) for key in item.evidence_ids]
    allowed = {canonical(c['name']) for c in context['allowed_ingredients']}
    names = {canonical(c.name) for c in guide.ingredient_candidates}
    if not names <= allowed or not set(fixture['required_ingredients']) <= names:
        raise ValueError('허용 밖 성분을 추가하거나 유지해야 할 성분을 삭제했습니다.')
    validate_guide(guide.model_copy(deep=True), fixture['refs'], Profile.model_validate(fixture['profile']))
    return guide


def run(fixtures, output, adapter):
    settings.adapter_path = adapter
    rows = [json.loads(line) for line in fixtures.read_text().splitlines()]
    model = LocalModel()
    config = {'fixture_sha256': hashlib.sha256(fixtures.read_bytes()).hexdigest(),
              'validation_sha256': hashlib.sha256((ROOT / 'ai/generate.py').read_bytes()).hexdigest(),
              'seed': 43, 'max_tokens': 1200, **SAMPLING}
    results = []
    with output.open('x') as stream:
        for fixture in rows:
            started = time.perf_counter()
            raw = model.generate(fixture['messages'], seed=43)
            result = {'case_id': fixture['case_id'], 'raw': raw, 'run_config': config}
            try:
                guide = check_response(raw, fixture)
                result.update(status='corrected', guide=guide.model_dump())
            except ValueError as exc:
                result.update(status='failed', error=str(exc))
            result['seconds'] = time.perf_counter() - started
            stream.write(json.dumps(result, ensure_ascii=False) + '\n')
            stream.flush()
            results.append(result)
            print(result['case_id'], result['status'], flush=True)
    summary = {'cases': len(results), 'corrected': sum(r['status'] == 'corrected' for r in results),
               'run_config': config, 'semantic_server_repairs': False,
               'scope': 'development failure replay, not an independent quality evaluation'}
    output.with_suffix('.summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--fixtures', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--adapter', default='')
    args = parser.parse_args()
    run(args.fixtures, args.output, args.adapter)
