"""Export unresolved ingredient spellings for review; never create aliases automatically."""
import json
from collections import Counter, defaultdict

from ai.ingredients import canonical, split_ingredients
from backend.config import ROOT, settings
from backend.db import Product, make_database


if __name__ == '__main__':
    factory = make_database(settings.resolved(settings.storage_path) / 'on_derma.sqlite')
    counts, examples = Counter(), defaultdict(set)
    with factory() as db:
        for product in db.query(Product):
            formulas = product.ingredient_formulas or [{'raw': product.ingredients_raw}]
            for formula in formulas:
                for name in split_ingredients(formula['raw']):
                    if canonical(name).startswith('raw:'):
                        counts[name] += 1
                        examples[name].add(product.goods_no)
    rows = [{'name': name, 'occurrences': count, 'goods_no_examples': sorted(examples[name])[:3]} for name, count in counts.most_common()]
    path = ROOT / 'data/reports/unmapped-ingredients.json'
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(rows, ensure_ascii=False, indent=2))
    print(json.dumps({'unmapped_spellings': len(rows), 'report': str(path)}, ensure_ascii=False))
