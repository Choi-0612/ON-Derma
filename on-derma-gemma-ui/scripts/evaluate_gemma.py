"""Run the initial Gemma comparison and retain unmodified generation attempts."""
import copy
import json

from ai.local_model import LocalModel
from backend.config import ROOT
from scripts.evaluate import run


def main():
    folder = ROOT / 'data/experiments/gemma-2026-10-24'
    output = folder / 'gemma-baseline.jsonl'
    if output.exists():
        raise FileExistsError('기존 평가를 덮어쓰지 않습니다. 새 결과 경로를 사용하세요.')
    original = LocalModel.generate
    case_number = 0
    with (folder / 'gemma-attempts.jsonl').open('x') as stream:
        def capture(self, messages, **kwargs):
            nonlocal case_number
            if kwargs.get('seed', 42) == 42:
                case_number += 1
            row = {'case_id': f'case-{case_number:02}', 'parameters': kwargs,
                   'messages': copy.deepcopy(messages)}
            try:
                raw = original(self, messages, **kwargs)
                row.update(raw=raw, metrics=copy.deepcopy(self.last_metrics))
                return raw
            except Exception as exc:
                row['error'] = f'{type(exc).__name__}: {exc}'
                raise
            finally:
                stream.write(json.dumps(row, ensure_ascii=False) + '\n')
                stream.flush()
        LocalModel.generate = capture
        try:
            run(limit=10, output=output)
        finally:
            LocalModel.generate = original


if __name__ == '__main__':
    main()
