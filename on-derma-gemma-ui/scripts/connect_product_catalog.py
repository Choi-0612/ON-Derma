"""Connect eligible crawler records without labelling them manually verified."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sqlite3

from ai.catalog import catalog_ingredient_ids, collected_product_issues
from backend.config import settings
from backend.db import Product, make_database, now


def connect(output, apply=False):
    path = settings.resolved(settings.storage_path) / 'on_derma.sqlite'
    factory = make_database(path)
    output.mkdir(parents=True, exist_ok=True)
    if apply:
        backup = output / ('before-connect-' + now().strftime('%Y%m%dT%H%M%S%f') + '.sqlite')
        with sqlite3.connect(path) as source, sqlite3.connect(backup) as target:
            source.backup(target)
    records = []
    with factory.begin() as db:
        for product in db.query(Product).order_by(Product.id):
            previous = product.status
            issues = collected_product_issues(product)
            target = previous if previous in ('verified', 'superseded') else 'needs_review' if issues else 'collected'
            if apply and previous not in ('verified', 'superseded'):
                product.status = target
                if target == 'collected':
                    product.ingredients = catalog_ingredient_ids(product)
            records.append({'id': product.id, 'category': product.category, 'before': previous, 'after': target, 'issues': issues})
    report = {'applied': apply, 'total': len(records), 'statuses': dict(Counter(row['after'] for row in records)),
              'issues': dict(Counter(issue for row in records if row['after'] == 'needs_review' for issue in row['issues'])), 'records': records}
    (output / ('applied.json' if apply else 'preview.json')).write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print(json.dumps({key: value for key, value in report.items() if key != 'records'}, ensure_ascii=False))
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    connect(args.output, args.apply)
