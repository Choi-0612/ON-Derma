"""Capture model attempts and exact validation errors for failed evaluation cases."""
import argparse
import copy
import json
from pathlib import Path
import time

import ai.generate as generation
from ai.pipeline import Pipeline
from backend.config import settings
from backend.db import make_database
from backend.schemas import Profile


def run(results, adapter, output, case_ids=None):
    settings.adapter_path = adapter
    rows = [json.loads(line) for line in results.read_text().splitlines() if line.strip()]
    pipe = Pipeline(make_database(settings.resolved(settings.storage_path) / 'on_derma.sqlite'))
    original_generate, original_validate = pipe.model.generate, generation.validate_guide
    attempts = []

    def capture(messages, **kwargs):
        raw = original_generate(messages, **kwargs)
        attempts.append({'messages': copy.deepcopy(messages), 'raw': raw, 'parameters': kwargs})
        return raw

    def validate(guide, refs, profile=None):
        attempts[-1]['before_validation'] = guide.model_dump()
        attempts[-1]['prepared_refs'] = refs
        try:
            return original_validate(guide, refs, profile)
        except ValueError as exc:
            attempts[-1]['validation_error'] = str(exc)
            raise

    pipe.model.generate, generation.validate_guide = capture, validate
    output.parent.mkdir(parents=True, exist_ok=True)
    try:
        with output.open('x') as stream:
            for row in rows:
                selected = row['case_id'] in case_ids if case_ids is not None else row['status'] != 'completed'
                if not selected:
                    continue
                attempts.clear()
                started = time.perf_counter()
                result = {'case_id': row['case_id'], 'profile': row['profile']}
                try:
                    result.update(status='completed', result=pipe.run(Profile.model_validate(row['profile'])))
                except Exception as exc:
                    result.update(status='failed', error=str(exc))
                result.update(attempts=attempts, seconds=time.perf_counter() - started)
                stream.write(json.dumps(result, ensure_ascii=False) + '\n')
                stream.flush()
                print(row['case_id'], result['status'], [a.get('validation_error') for a in attempts], flush=True)
    finally:
        pipe.model.generate, generation.validate_guide = original_generate, original_validate


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--results', type=Path, required=True)
    parser.add_argument('--adapter', required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--case-ids', nargs='+', help='재현할 문진 ID; 생략하면 실패한 문진만 실행')
    args = parser.parse_args()
    run(args.results, args.adapter, args.output, args.case_ids)
