"""Import the reviewed TOP100 snapshot using main-product formulas and option stock."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3

from ai.catalog import collected_product_issues
from ai.ingredients import ingredient_ids
from backend.config import ROOT, settings
from backend.db import Product, make_database, now

REVIEW_PATH = ROOT / 'data/catalog/oliveyoung_top100_review.json'


def prepare_product(item, review):
    if (review['goods_no'], review['source_name']) != (item['goods_no'], item['product_name']):
        raise ValueError('수동 검토한 상품번호·상품명과 수집본이 다릅니다.')
    components = item['ingredients']['components']
    selections = review['main_component_by_option']
    options = item['price']['options']
    if not options or len({option['option_no'] for option in options}) != len(options):
        raise ValueError('상품 옵션이 없거나 중복됩니다.')
    if set(selections) - {option['option_no'] for option in options}:
        raise ValueError('검토표에 수집본에 없는 옵션이 있습니다.')
    records = []
    for option in options:
        if type(option['sold_out']) is not bool:
            raise ValueError('옵션별 품절 여부 확인이 필요합니다.')
        index = selections.get(option['option_no'])
        component = None
        if index is not None:
            if type(index) is not int or not 0 <= index < len(components):
                raise ValueError('본품 성분표 인덱스가 유효하지 않습니다.')
            component = components[index]
            role = component['role'] + ' ' + (component['label'] or '')
            if any(word in role for word in ('증정', '사은품', '샘플')) and '본품' not in role:
                raise ValueError('증정품 성분표를 본품으로 선택할 수 없습니다.')
        # Unidentified formulas stay in the source snapshot, never in a recommendable row.
        raw = component['ingredients'] if component else ''
        name = review.get('name_by_component', {}).get(str(index), review.get('name', item['product_name']))
        product = Product(
            id=f"{item['goods_no']}:top100:{option['option_no']}", goods_no=item['goods_no'],
            variant=option['option_name'] or (component['label'] if component else '') or '',
            name=name, brand=item['brand'], category=review['category'],
            volume=component['volume_text'] if component else '',
            price=option['display_sale_price_krw'], sold_out=option['sold_out'], oliveyoung_rank=item['rank'],
            image_url=item['image_url'], oliveyoung_url=item['detail_url'],
            ingredients_raw=raw, ingredients=ingredient_ids(raw), ingredient_formulas=[],
            ingredient_source_url=item['ingredients']['source_url'], status='needs_review',
            checked_at=datetime.fromisoformat(item['collected_at']).astimezone(timezone.utc).replace(tzinfo=None),
        )
        issues = collected_product_issues(product)
        if not issues:
            product.status = 'collected'
        records.append((product, issues))
    return records


def import_top100(source, output, apply=False, database=None, review_path=REVIEW_PATH):
    snapshot = json.loads(source.read_text(encoding='utf-8'))
    reviews = json.loads(review_path.read_text(encoding='utf-8'))
    items = snapshot['items']
    if sorted(item['rank'] for item in items) != list(range(1, 101)) or len({item['goods_no'] for item in items}) != 100:
        raise ValueError('중복·누락 없는 TOP100 수집본이 필요합니다.')
    if reviews['ranking_page_fetched_at'] != snapshot['summary']['ranking_page_fetched_at']:
        raise ValueError('이 수집 시점에 대한 수동 검토표가 필요합니다.')
    review_by_goods = {review['goods_no']: review for review in reviews['items']}
    if len(review_by_goods) != 100 or set(review_by_goods) != {item['goods_no'] for item in items}:
        raise ValueError('100개 상품 모두에 대한 중복 없는 수동 검토가 필요합니다.')
    prepared = [(item, *entry) for item in items for entry in prepare_product(item, review_by_goods[item['goods_no']])]
    ranking_time = datetime.fromisoformat(snapshot['summary']['ranking_page_fetched_at']).astimezone(timezone.utc).replace(tzinfo=None)
    for _, product, _ in prepared:
        product.ranking_checked_at = ranking_time
    output.mkdir(parents=True, exist_ok=True)
    backup = None
    superseded = 0
    if apply:
        path = database or settings.resolved(settings.storage_path) / 'on_derma.sqlite'
        if path.exists():
            backup = output / ('before-top100-' + now().strftime('%Y%m%dT%H%M%S%f') + '.sqlite')
            with sqlite3.connect(path) as original, sqlite3.connect(backup) as copy:
                original.backup(copy)
        factory = make_database(path)
        with factory.begin() as db:
            # Older variants must not bypass the new main-product and stock decisions.
            for product in db.query(Product).filter(Product.goods_no.in_(review_by_goods)):
                product.status = 'superseded'
                superseded += 1
            for _, product, _ in prepared:
                db.merge(product)
    records = [{'rank': item['rank'], 'id': product.id, 'goods_no': product.goods_no,
                'category': product.category, 'variant': product.variant, 'sold_out': product.sold_out,
                'status': product.status, 'issues': issues,
                'main_component': review_by_goods[product.goods_no]['main_component_by_option'].get(product.id.rsplit(':', 1)[1]),
                'review_reason': review_by_goods[product.goods_no]['reason']}
               for item, product, issues in prepared]
    eligible = [row for row in records if row['status'] == 'collected' and not row['sold_out']]
    report = {'applied': apply, 'source': str(source.resolve()),
              'ranking_page_fetched_at': snapshot['summary']['ranking_page_fetched_at'],
              'backup': str(backup) if backup else None, 'superseded_records': superseded,
              'ranked_products': len(items), 'option_records': len(records),
              'eligible_products': len({row['goods_no'] for row in eligible}), 'eligible_options': len(eligible),
              'fully_sold_out_ranks': [item['rank'] for item in items if all(option['sold_out'] for option in item['price']['options'])],
              'category_corrections': [{'rank': item['rank'], 'name': item['product_name'], 'category': review_by_goods[item['goods_no']]['category']}
                                       for item in items if review_by_goods[item['goods_no']].get('category_correction_reason')],
              'issues': dict(Counter(issue for row in records for issue in row['issues'])), 'records': records}
    (output / ('applied.json' if apply else 'preview.json')).write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({key: value for key, value in report.items() if key != 'records'}, ensure_ascii=False))
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--file', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    import_top100(args.file, args.output, args.apply)
