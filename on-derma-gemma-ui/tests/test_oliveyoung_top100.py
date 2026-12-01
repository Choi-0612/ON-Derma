from copy import deepcopy
import json
import sqlite3

import pytest

from ai.ingredients import ingredient_ids
from ai.recommend import product_coverage, recommend
from backend.db import Product, make_database
from backend.schemas import IngredientCandidate
from scripts.import_oliveyoung_top100 import REVIEW_PATH, import_top100, prepare_product


def item_fixture():
    goods = 'A000000000001'
    url = f'https://www.oliveyoung.co.kr/store/goods/getGoodsDetail.do?goodsNo={goods}'
    item = {'rank': 1, 'goods_no': goods, 'product_name': '시험 크림 (+세럼 증정)', 'brand': '시험',
            'detail_url': url, 'image_url': 'https://example.com/cream.jpg',
            'collected_at': '2026-11-07T21:55:41+09:00',
            'price': {'options': [
                {'option_no': '001', 'option_name': '본품', 'display_sale_price_krw': 10000, 'sold_out': False},
                {'option_no': '002', 'option_name': '본품 더블', 'display_sale_price_krw': 20000, 'sold_out': True}]},
            'ingredients': {'source_url': url, 'components': [
                {'label': '크림', 'role': '본품', 'volume_text': '50ml', 'ingredients': '정제수, 나이아신아마이드'},
                {'label': '세럼', 'role': '증정품', 'volume_text': '10ml', 'ingredients': '정제수, 살리실릭애씨드'}]}}
    review = {'goods_no': goods, 'source_name': item['product_name'], 'category': 'cream',
              'main_component_by_option': {'001': 0, '002': 0}, 'reason': '본품 크림만 선택'}
    return item, review


def candidate(name):
    return IngredientCandidate(name=name, reason='자료 근거', evidence_ids=['skincare:test'])


def test_gift_only_ingredient_never_matches_or_excludes_main_product(tmp_path, profile):
    item, review = item_fixture()
    factory = make_database(tmp_path / 'products.sqlite')
    with factory.begin() as db:
        for product, issues in prepare_product(item, review):
            assert not issues
            db.add(product)
    assert recommend(factory, profile, [candidate('살리실릭애씨드')]) == []
    profile.excluded_ingredients = ['살리실릭애씨드']
    products = recommend(factory, profile, [candidate('나이아신아마이드')])
    assert len(products) == 1
    assert products[0]['variant'] == '본품'
    assert 'salicylic_acid' not in products[0]['ingredients']
    assert '세럼' not in products[0]['ingredients_raw']


@pytest.mark.parametrize('status', ['verified', 'collected'])
@pytest.mark.parametrize('mode', ['ingredients', 'oliveyoung'])
def test_sold_out_products_never_enter_recommendations_or_coverage(tmp_path, profile, status, mode):
    item, review = item_fixture()
    factory = make_database(tmp_path / 'sold.sqlite')
    with factory.begin() as db:
        for product, _ in prepare_product(item, review):
            product.sold_out = True
            product.status = status
            db.add(product)
    candidates = [candidate('나이아신아마이드')]
    assert recommend(factory, profile, candidates, mode=mode) == []
    assert product_coverage(factory, [], candidates, profile)[0]['eligible_count'] == 0


def test_cheaper_sold_out_option_cannot_satisfy_budget(tmp_path, profile):
    item, review = item_fixture()
    item['price']['options'][0].update(sold_out=True, display_sale_price_krw=1000)
    item['price']['options'][1].update(sold_out=False, display_sale_price_krw=40000)
    factory = make_database(tmp_path / 'budget.sqlite')
    with factory.begin() as db:
        for product, _ in prepare_product(item, review):
            db.add(product)
    assert recommend(factory, profile, [candidate('나이아신아마이드')]) == []
    profile.budget = 40000
    assert recommend(factory, profile, [candidate('나이아신아마이드')])[0]['price'] == 40000


def test_unidentified_formula_and_explicit_gift_cannot_be_imported_as_main():
    item, review = item_fixture()
    review['main_component_by_option'] = {}
    assert all(product.status == 'needs_review' and not product.ingredients for product, _ in prepare_product(item, review))
    review['main_component_by_option'] = {'001': 1}
    with pytest.raises(ValueError, match='증정품'):
        prepare_product(item, review)


def test_review_does_not_silently_apply_to_a_different_product_name():
    item, review = item_fixture()
    item['product_name'] = '다른 크림'
    with pytest.raises(ValueError, match='상품번호·상품명'):
        prepare_product(item, review)


def test_existing_database_gains_stock_column_without_losing_products(tmp_path):
    path = tmp_path / 'legacy.sqlite'
    factory = make_database(path)
    item, review = item_fixture()
    product, _ = prepare_product(item, review)[0]
    with factory.begin() as db:
        db.add(product)
    factory.kw['bind'].dispose()
    with sqlite3.connect(path) as db:
        db.execute('ALTER TABLE products DROP COLUMN sold_out')
        db.execute('ALTER TABLE products DROP COLUMN oliveyoung_rank')
        db.execute('ALTER TABLE products DROP COLUMN ranking_checked_at')
    factory = make_database(path)
    with factory() as db:
        existing = db.get(Product, product.id)
        assert existing.sold_out is False
        assert existing.oliveyoung_rank is None and existing.ranking_checked_at is None
        assert existing.ingredients == ingredient_ids('정제수, 나이아신아마이드')


def test_snapshot_import_replaces_old_variants_and_survives_catalog_reconnect(tmp_path, profile, monkeypatch):
    from backend.config import settings
    from scripts.connect_product_catalog import connect
    item, review = item_fixture()
    snapshot = {'summary': {'ranking_page_fetched_at': '2026-11-07T21:55:30+09:00'}, 'items': []}
    reviews = {'ranking_page_fetched_at': snapshot['summary']['ranking_page_fetched_at'], 'items': []}
    for rank in range(1, 101):
        row, decision = deepcopy(item), deepcopy(review)
        row['rank'] = rank
        row['goods_no'] = decision['goods_no'] = f'A{rank:012d}'
        row['detail_url'] = row['ingredients']['source_url'] = f"https://www.oliveyoung.co.kr/store/goods/getGoodsDetail.do?goodsNo={row['goods_no']}"
        snapshot['items'].append(row)
        reviews['items'].append(decision)
    source, review_file = tmp_path / 'source.json', tmp_path / 'review.json'
    source.write_text(json.dumps(snapshot), encoding='utf-8')
    review_file.write_text(json.dumps(reviews), encoding='utf-8')
    path = tmp_path / 'on_derma.sqlite'
    factory = make_database(path)
    with factory.begin() as db:
        old, _ = prepare_product(item, review)[0]
        old.id, old.status = item['goods_no'] + ':legacy', 'verified'
        old.ingredients_raw = '정제수, 살리실릭애씨드'
        old.ingredients = ingredient_ids(old.ingredients_raw)
        db.add(old)
    before = source.read_bytes()
    import_top100(source, tmp_path / 'report', database=path, review_path=review_file)
    with factory() as db:
        assert db.get(Product, old.id).status == 'verified'
    report = import_top100(source, tmp_path / 'report', apply=True, database=path, review_path=review_file)
    assert report['eligible_products'] == 100
    assert report['eligible_options'] == 100
    assert source.read_bytes() == before
    assert len(list((tmp_path / 'report').glob('before-top100-*.sqlite'))) == 1
    monkeypatch.setattr(settings, 'storage_path', tmp_path)
    connect(tmp_path / 'reconnect', apply=True)
    with factory() as db:
        assert db.get(Product, old.id).status == 'superseded'
    assert recommend(factory, profile, [candidate('살리실릭애씨드')]) == []
    assert all(product['variant'] == '본품' for product in recommend(factory, profile, [candidate('나이아신아마이드')]))


def test_reviewed_categories_and_distinct_serum_options():
    reviews = json.loads(REVIEW_PATH.read_text(encoding='utf-8'))['items']
    assert len(reviews) == len({row['goods_no'] for row in reviews}) == 100
    by_goods = {row['goods_no']: row for row in reviews}
    assert by_goods['A000000255227']['category'] == 'lotion'
    assert by_goods['A000000231822']['category'] == 'powder'
    assert by_goods['A000001001884']['category'] == 'lotion'
    serum = by_goods['A000000237634']
    assert serum['category'] == 'serum'
    assert serum['main_component_by_option']['008'] != serum['main_component_by_option']['007']
    assert serum['main_component_by_option']['004'] == 2


def test_existing_set_gift_does_not_count_for_matching_or_exclusions(tmp_path, profile):
    factory = make_database(tmp_path / 'set.sqlite')
    item, review = item_fixture()
    product, _ = prepare_product(item, review)[0]
    product.category = 'set'
    product.ingredients_raw = '[본품 토너]정제수, 나이아신아마이드 [증정 세럼]정제수, 살리실릭애씨드'
    product.ingredients = ingredient_ids(product.ingredients_raw)
    product.status = 'verified'
    with factory.begin() as db:
        db.add(product)
    profile.product_category = 'set'
    profile.excluded_ingredients = ['살리실릭애씨드']
    assert recommend(factory, profile, [candidate('살리실릭애씨드')]) == []
    products = recommend(factory, profile, [candidate('나이아신아마이드')])
    assert len(products) == 1
    assert products[0]['matched_components'] == [{'label': '본품 토너', 'ingredients': ['나이아신아마이드']}]
    assert 'salicylic_acid' not in products[0]['ingredients']
