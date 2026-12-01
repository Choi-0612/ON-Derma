"""Add original ingredient explanation sections without changing source splits."""
import argparse
from collections import Counter
import json
from pathlib import Path

from backend.config import settings
from scripts.data import dataset_root, normalize_record, raw_records


def enrich(output):
    if output.exists():
        raise ValueError('기존 가공 자료를 덮어쓰지 않습니다.')
    annotations = {}
    for origin, data, error in raw_records('skincare', dataset_root('skincare')):
        if error:
            raise ValueError(error)
        row = normalize_record('skincare', data, origin)
        annotations.setdefault(row['record_id'], row['ingredient_explanations'])
    output.mkdir(parents=True)
    counts = Counter()
    source = settings.resolved(settings.processed_path)
    for name in ('knowledge.jsonl', 'heldout.jsonl'):
        with (source / name).open() as stream, (output / name).open('w') as target:
            for line in stream:
                row = json.loads(line)
                if row['dataset'] == 'skincare':
                    row['ingredient_explanations'] = annotations[row['record_id']]
                    counts['skincare_records'] += 1
                    counts['with_explanations'] += bool(row['ingredient_explanations'])
                target.write(json.dumps(row, ensure_ascii=False) + '\n')
                counts[name] += 1
    report = {'source': str(source), 'output': str(output), 'counts': dict(counts),
              'policy': 'Original answer, ID, group, quality, content hash and split unchanged. Added dataset-authored explanation sections are not independently verified efficacy claims.'}
    (output / 'enrichment-report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    enrich(parser.parse_args().output)
