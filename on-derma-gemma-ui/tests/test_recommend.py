from datetime import timedelta

import pytest

from ai.ingredients import canonical, ingredient_ids, present_in_text, supports_candidate
from ai.recommend import recommend
from backend.db import Product, make_database, now
from backend.schemas import IngredientCandidate


def test_aliases_keep_derivatives_distinct():
    assert canonical(' Panthenol ') == canonical('판테놀')
    assert canonical('판테놀(20,000ppm)') == canonical('판테놀')
    assert canonical('나이아신아마이드*') == canonical('Niacinamide')
    assert canonical('나이아신아마이드 20%') == canonical('Niacinamide')
    assert 'raw:1,2헥산다이올' in ingredient_ids('정제수, 1,2-헥산다이올, 판테놀')
    assert canonical('히알루론산') != canonical('Sodium Hyaluronate')
    assert canonical('레티놀') != canonical('Retinyl Palmitate')
    assert canonical('에탄올') != canonical('변성알코올')
    assert present_in_text('판테놀', '판테놀, 글리세린')
    assert present_in_text('판테놀', '판테놀은 보습 성분으로 언급됩니다.')
    assert not present_in_text('판테놀', '판테놀유도체')
    assert supports_candidate('판테놀', '판테놀은 보습 성분으로 언급됩니다.')
    assert not supports_candidate('레티놀', '레티놀은 피하는 것이 좋습니다.')
    assert not supports_candidate('향료', '향료가 포함됩니다.')
    assert ingredient_ids('정제수@판테놀@나이아신아마이드') == ['niacinamide', 'panthenol', 'water']


@pytest.mark.parametrize('text,expected', [
    ('2-O-에틸 아스코르빈산은 항산화 성분입니다.', False),
    ('3-O-에틸 아스코빅애씨드는 비타민 C 유도체입니다.', False),
    ('3-O-ethyl Ascorbic Acid supports skin care.', False),
    ('O-Ascorbic Acid is mentioned.', False),
    ('아스코르빈산 유도체를 추천합니다.', False),
    ('Ascorbic Acid derivatives are mentioned.', False),
    ('아스코르빈산은 항산화 성분입니다.', True),
    ('2-O-에틸 아스코르빈산 대신 아스코르빈산을 설명합니다.', True),
])
def test_text_mentions_do_not_map_derivatives_to_base_ingredient(text, expected):
    assert present_in_text('아스코빅애씨드', text) is expected


@pytest.mark.parametrize('price,raw,status,category,expected', [
    (30000, '정제수, 판테놀', 'verified', 'cream', 1),
    (30001, '정제수, 판테놀', 'verified', 'cream', 0),
    (None, '정제수, 판테놀', 'verified', 'cream', 0),
    (10000, '판테놀, 향료', 'verified', 'cream', 0),
    (10000, '판테놀, Parfum', 'verified', 'cream', 0),
    (10000, '', 'verified', 'cream', 0),
    (10000, '판테놀', 'needs_review', 'cream', 0),
    (10000, '판테놀', 'verified', 'serum', 0),
    (10000, '정제수', 'verified', 'cream', 0),
])
@pytest.mark.parametrize('mode', ['ingredients', 'oliveyoung'])
def test_product_constraints(tmp_path, profile, price, raw, status, category, expected, mode):
    factory = make_database(tmp_path / 'products.sqlite')
    with factory.begin() as db:
        db.add(Product(id='test:default', goods_no='test', oliveyoung_rank=1, name='시험용 상품', category=category, price=price, ingredients_raw=raw, ingredients=ingredient_ids(raw), status=status, oliveyoung_url='https://www.oliveyoung.co.kr/'))
    candidate = IngredientCandidate(name='판테놀', reason='자료에 등장', evidence_ids=['skincare:test'])
    result = recommend(factory, profile, [candidate], mode=mode)
    assert len(result) == expected
    if result:
        assert result[0]['matched_ingredients'][0]['name'] == '판테놀'
        assert result == recommend(factory, profile, [candidate], mode=mode)


def _comparison_product(db, number, raw, *, category='cream', price=20000, status='verified', age=0, goods=None):
    key = goods or f'A{number:012d}'
    db.add(Product(id=f'{key}:{number}', goods_no=key, name=f'시험 제품 {number}', category=category,
                   price=price, ingredients_raw=raw, ingredients=ingredient_ids(raw), status=status, oliveyoung_rank=int(key[1:]),
                   checked_at=now() - timedelta(days=age), oliveyoung_url=f'https://www.oliveyoung.co.kr/store/goods/getGoodsDetail.do?goodsNo={key}',
                   ingredient_source_url=f'https://www.oliveyoung.co.kr/store/goods/getGoodsDetail.do?goodsNo={key}'))


def _comparison_candidates():
    return [IngredientCandidate(name=name, reason='문진과 원문 역할 연결', evidence_ids=['skincare:test'])
            for name in ('나이아신아마이드', '살리실릭애씨드')]


def test_partial_products_only_appear_in_oliveyoung_mode_without_a_three_item_limit(tmp_path, profile):
    from ai.recommend import product_coverage
    factory = make_database(tmp_path / 'coverage.sqlite')
    with factory.begin() as db:
        for number in range(1, 5):
            _comparison_product(db, number, '정제수, 나이아신아마이드')
        _comparison_product(db, 5, '정제수, 살리실릭애씨드', status='collected', age=10)
    assert recommend(factory, profile, _comparison_candidates()) == []
    result = recommend(factory, profile, _comparison_candidates(), mode='oliveyoung')
    assert [p['oliveyoung_rank'] for p in result] == [1, 2, 3, 4, 5]
    assert all((p['matched_count'], p['recommended_count']) == (1, 2) for p in result)
    assert [item['shown_count'] for item in product_coverage(factory, result, _comparison_candidates(), profile)] == [4, 1]


def test_coverage_distinguishes_missing_category_budget_and_excluded_ingredient(tmp_path, profile):
    from ai.recommend import product_coverage
    factory = make_database(tmp_path / 'constraints.sqlite')
    with factory.begin() as db:
        _comparison_product(db, 1, '정제수, 나이아신아마이드')
        _comparison_product(db, 2, '정제수, 살리실릭애씨드, 향료', price=40000, category='serum', status='collected')
    candidates = _comparison_candidates()
    assert product_coverage(factory, recommend(factory, profile, candidates, mode='oliveyoung'), candidates, profile)[1]['status'] == 'no_category'
    profile.product_category = 'serum'
    assert product_coverage(factory, [], candidates, profile)[1]['status'] == 'filtered'
    profile.budget = None
    assert product_coverage(factory, [], candidates, profile)[1]['status'] == 'filtered'  # Excluded fragrance still applies.
    profile.excluded_ingredients = []
    result = recommend(factory, profile, candidates, mode='oliveyoung')
    assert product_coverage(factory, result, candidates, profile)[1]['shown_count'] == 1


def test_unconnected_and_mixed_records_cannot_fabricate_product_coverage(tmp_path, profile):
    from ai.recommend import product_coverage
    factory = make_database(tmp_path / 'pending.sqlite')
    with factory.begin() as db:
        _comparison_product(db, 1, '정제수, 나이아신아마이드')
        _comparison_product(db, 2, '정제수, 살리실릭애씨드', status='needs_review')
        _comparison_product(db, 3, '[본품]정제수, 나이아신아마이드 [증정]정제수, 살리실릭애씨드', status='collected')
    result = recommend(factory, profile, _comparison_candidates(), mode='oliveyoung')
    assert len(result) == 1
    assert product_coverage(factory, result, _comparison_candidates(), profile)[1]['status'] == 'no_product'


def test_product_with_both_ingredients_covers_both_without_duplicate_cards(tmp_path, profile):
    from ai.recommend import product_coverage
    factory = make_database(tmp_path / 'both.sqlite')
    with factory.begin() as db:
        _comparison_product(db, 1, '정제수, 나이아신아마이드, 살리실릭애씨드', status='collected')
        _comparison_product(db, 2, '정제수, 나이아신아마이드', goods='A000000000001', age=1)
    result = recommend(factory, profile, _comparison_candidates())
    assert len(result) == 1
    assert [item['shown_count'] for item in product_coverage(factory, result, _comparison_candidates(), profile)] == [1, 1]


def test_all_matching_products_are_returned_price_sorted_even_above_ten(tmp_path, profile):
    factory = make_database(tmp_path / 'all.sqlite')
    with factory.begin() as db:
        for number in range(1, 24):
            _comparison_product(db, number, '정제수, 나이아신아마이드, 살리실릭애씨드', price=30000-number*100)
    result = recommend(factory, profile, _comparison_candidates())
    assert len(result) == 23
    assert [p['price'] for p in result] == sorted(p['price'] for p in result)
    assert result[0]['oliveyoung_rank'] == 23  # Ingredient mode does not use popularity for priority.
    assert all(p['matched_count'] == p['recommended_count'] == 2 for p in result)


def test_catalog_connection_is_backed_up_and_does_not_claim_manual_verification(tmp_path, monkeypatch):
    from backend.config import settings
    from scripts.connect_product_catalog import connect
    monkeypatch.setattr(settings, 'storage_path', tmp_path)
    factory = make_database(tmp_path / 'on_derma.sqlite')
    with factory.begin() as db:
        _comparison_product(db, 1, '정제수, 살리실릭애씨드', status='needs_review')
        _comparison_product(db, 2, '정제수, 판테놀', status='needs_review', category='toner')
        _comparison_product(db, 3, '[본품]정제수, 판테놀 [증정]정제수, 살리실릭애씨드', status='needs_review')
    report = connect(tmp_path / 'report', apply=False)
    with factory() as db:
        assert db.get(Product, 'A000000000001:1').status == 'needs_review'
    assert report['statuses']['collected'] == 2
    connect(tmp_path / 'report', apply=True)
    assert len(list((tmp_path / 'report').glob('before-connect-*.sqlite'))) == 1
    with factory() as db:
        assert db.get(Product, 'A000000000001:1').status == 'collected'
        assert db.get(Product, 'A000000000002:2').status == 'collected'
        assert db.get(Product, 'A000000000003:3').status == 'needs_review'


@pytest.mark.parametrize('category', ['cream', 'serum', 'toner', 'lotion', 'mist_oil'])
def test_collected_products_in_each_category_follow_the_same_constraints(tmp_path, profile, category):
    factory = make_database(tmp_path / 'categories.sqlite')
    profile.product_category = category
    with factory.begin() as db:
        _comparison_product(db, 1, '정제수, 살리실릭애씨드', category=category, status='collected')
        _comparison_product(db, 2, '정제수, 살리실릭애씨드, 향료', category=category, status='collected')
        _comparison_product(db, 3, '정제수, 살리실릭애씨드', category=category, status='collected', price=30001)
    result = recommend(factory, profile, _comparison_candidates(), mode='oliveyoung')
    assert [p['id'] for p in result] == ['A000000000001:1']
    assert result[0]['category'] == category


def test_sets_match_ingredients_to_named_components_and_keep_exclusions(tmp_path, profile):
    from ai.catalog import collected_product_issues
    factory = make_database(tmp_path / 'sets.sqlite')
    profile.product_category = 'set'
    with factory.begin() as db:
        _comparison_product(db, 1, '[토너]정제수, 나이아신아마이드 [로션]정제수, 살리실릭애씨드', category='set', status='collected')
        _comparison_product(db, 2, '[토너]정제수, 나이아신아마이드 [로션]정제수, 살리실릭애씨드, 향료', category='set', status='collected')
        _comparison_product(db, 3, '정제수, 나이아신아마이드, 살리실릭애씨드', category='set', status='collected')
        assert 'set_requires_review' in collected_product_issues(db.get(Product, 'A000000000003:3'))
    result = recommend(factory, profile, _comparison_candidates())
    assert len(result) == 1
    assert result[0]['matched_components'] == [
        {'label': '토너', 'ingredients': ['나이아신아마이드']},
        {'label': '로션', 'ingredients': ['살리실릭애씨드']},
    ]
    assert '토너 — 나이아신아마이드' in result[0]['reason']
    assert '로션 — 살리실릭애씨드' in result[0]['reason']


def test_variant_ingredients_are_not_combined_into_one_card(tmp_path, profile):
    from ai.recommend import product_coverage
    factory = make_database(tmp_path / 'variants.sqlite')
    with factory.begin() as db:
        _comparison_product(db, 1, '정제수, 나이아신아마이드', age=0)
        _comparison_product(db, 2, '정제수, 살리실릭애씨드', goods='A000000000001', age=1)
    result = recommend(factory, profile, _comparison_candidates(), mode='oliveyoung')
    assert len(result) == 1
    assert [item['shown_count'] for item in product_coverage(factory, result, _comparison_candidates(), profile)] == [1, 0]
    assert product_coverage(factory, result, _comparison_candidates(), profile)[1]['status'] == 'not_shown'
