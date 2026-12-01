from datetime import datetime

from ai.ingredients import ingredient_ids
from ai.recommend import product_recommendations, recommend
from backend.db import Analysis, Product
from backend.schemas import IngredientCandidate
from tests.conftest import wait_result
from tests.test_api import start
from tests.test_recommend import _comparison_product, _comparison_candidates


def test_popularity_and_price_produce_different_lists_with_explicit_match_counts(tmp_path, profile):
    from backend.db import make_database
    factory = make_database(tmp_path / 'tabs.sqlite')
    with factory.begin() as db:
        _comparison_product(db, 1, '정제수, 나이아신아마이드', price=25000)
        _comparison_product(db, 2, '정제수, 나이아신아마이드, 살리실릭애씨드', price=10000)
        _comparison_product(db, 3, '정제수, 나이아신아마이드, 살리실릭애씨드', price=15000)
    result = product_recommendations(factory, profile, _comparison_candidates())
    assert [p['oliveyoung_rank'] for p in result['product_lists']['ingredients']] == [2, 3]
    assert [p['oliveyoung_rank'] for p in result['product_lists']['oliveyoung']] == [1, 2, 3]
    first = result['product_lists']['oliveyoung'][0]
    assert (first['matched_count'], first['recommended_count']) == (1, 2)
    assert len(result['products']) == 3


def test_all_ingredients_must_be_in_one_option_and_each_tab_keeps_its_actual_price(tmp_path, profile):
    from backend.db import make_database
    factory = make_database(tmp_path / 'options.sqlite')
    with factory.begin() as db:
        _comparison_product(db, 1, '정제수, 나이아신아마이드', price=5000)
        _comparison_product(db, 2, '정제수, 나이아신아마이드, 살리실릭애씨드', goods='A000000000001', price=25000)
    result = product_recommendations(factory, profile, _comparison_candidates())
    assert result['product_lists']['ingredients'][0]['price'] == 25000
    assert result['product_lists']['oliveyoung'][0]['price'] == 5000
    assert {p['id'] for p in result['products']} == {'A000000000001:1', 'A000000000001:2'}
    assert [row['shown_count'] for row in result['ingredient_coverage']] == [1, 1]
    with factory.begin() as db:
        product = db.get(Product, 'A000000000001:2')
        product.ingredients_raw = '정제수, 살리실릭애씨드'
        product.ingredients = ingredient_ids(product.ingredients_raw)
    assert recommend(factory, profile, _comparison_candidates()) == []


def test_aliases_count_once_and_an_empty_candidate_list_never_matches(tmp_path, profile):
    from backend.db import make_database
    factory = make_database(tmp_path / 'aliases.sqlite')
    with factory.begin() as db:
        _comparison_product(db, 1, '정제수, 판테놀')
    candidates = [IngredientCandidate(name=name, reason='근거', evidence_ids=['skincare:test']) for name in ('판테놀', 'Panthenol')]
    products = recommend(factory, profile, candidates)
    assert (products[0]['matched_count'], products[0]['recommended_count']) == (1, 1)
    assert len(products[0]['matched_ingredients']) == 1
    assert product_recommendations(factory, profile, [])['product_lists'] == {'ingredients': [], 'oliveyoung': []}


def test_unranked_sold_out_and_outside_top100_records_never_enter_either_tab(tmp_path, profile):
    from backend.db import make_database
    factory = make_database(tmp_path / 'scope.sqlite')
    with factory.begin() as db:
        for number in range(1, 5):
            _comparison_product(db, number, '정제수, 나이아신아마이드, 살리실릭애씨드')
        db.get(Product, 'A000000000001:1').oliveyoung_rank = None
        db.get(Product, 'A000000000002:2').sold_out = True
        db.get(Product, 'A000000000003:3').oliveyoung_rank = 101
    result = product_recommendations(factory, profile, _comparison_candidates())
    assert all([p['oliveyoung_rank'] for p in rows] == [4] for rows in result['product_lists'].values())


def test_products_endpoint_and_old_guide_restore_compute_both_lists_without_ai_rerun(client, profile, guide_data, monkeypatch):
    key = start(client, profile)
    first = wait_result(client, client.post(f'/api/sessions/{key}/analyses').json()['id'])
    guide_data['ingredient_candidates'].append({'name': '나이아신아마이드', 'reason': '근거', 'evidence_ids': ['skincare:test']})
    with client.app.state.factory.begin() as db:
        analysis = db.get(Analysis, first['id'])
        analysis.result = analysis.result | {'guide': guide_data}
        for number, raw in [(1, '정제수, 판테놀'), (2, '정제수, 판테놀, 나이아신아마이드')]:
            _comparison_product(db, number, raw, price=20000-number*1000)
            db.get(Product, f'A{number:012d}:{number}').ranking_checked_at = datetime(2026, 11, 7, 12, 55, 30)
    restored = client.get(f'/api/sessions/{key}').json()['analyses'][-1]['result']
    assert len(restored['product_lists']['ingredients']) == 1
    assert len(restored['product_lists']['oliveyoung']) == 2
    assert restored['products'][0]['ranking_checked_at'] == '2026-11-07T12:55:30+00:00'
    captured = []
    model = client.app.state.runtime['pipeline'].model
    original = model.generate

    def capture(messages, **kwargs):
        import json
        captured.append(json.loads(messages[1]['content']))
        return original(messages, **kwargs)

    monkeypatch.setattr(model, 'generate', capture)
    followup = client.post(f'/api/sessions/{key}/messages', json={'content': '제품 후보를 설명해줘'}).json()
    assert wait_result(client, followup['id'])['status'] == 'completed'
    assert len(captured[0]['products']) == 2  # The old saved guide had an empty product list.
    response = client.post(f'/api/sessions/{key}/products', json={'product_category': 'cream', 'budget': 30000}).json()['result']
    assert response['product_lists'] == restored['product_lists']
    assert client.app.state.runtime['pipeline'].runs == 1
    empty = client.post(f'/api/sessions/{key}/products', json={'product_category': 'cream', 'budget': 0}).json()['result']
    assert empty['product_lists'] == {'ingredients': [], 'oliveyoung': []}
