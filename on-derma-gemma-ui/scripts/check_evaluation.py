"""Check saved real-model results against evidence and the actual product DB."""
import argparse
import json
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from ai.generate import validate_guide
from ai.ingredients import canonical
from backend.config import ROOT, settings
from backend.db import Product, make_database
from backend.schemas import Guide, Profile


def check(path, output=None):
    rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    factory = make_database(settings.resolved(settings.storage_path) / 'on_derma.sqlite')
    violations = []
    checked_products = 0
    for row in rows:
        if row['status'] != 'completed':
            continue
        profile = Profile.model_validate(row['profile'])
        result = row['result']
        try:
            assert result['profile'] == profile.model_dump(), '문진 불일치'
            refs = {kind: [ref for ref in result['evidence'] if ref['dataset'] == kind] for kind in ('makeup', 'skincare')}
            guide = validate_guide(Guide.model_validate(result['guide']), refs, profile)
            candidates = {canonical(candidate.name) for candidate in guide.ingredient_candidates}
            excluded = {canonical(name) for name in profile.excluded_ingredients}
            assert len(result['products']) <= 3, '추천 개수 초과'
            seen = set()
            with factory() as db:
                for product in result['products']:
                    checked_products += 1
                    actual = db.get(Product, product['id'])
                    assert actual is not None and actual.status == 'verified', '미검수 또는 없는 상품'
                    assert actual.goods_no not in seen, '같은 상품 중복'
                    seen.add(actual.goods_no)
                    assert actual.category == profile.product_category, '제품군 불일치'
                    assert product['price'] == actual.price and product['ingredients_raw'] == actual.ingredients_raw, 'DB와 상품 정보 불일치'
                    if profile.budget is not None:
                        assert actual.price is not None and actual.price <= profile.budget, '예산 초과'
                    assert not excluded.intersection(actual.ingredients), '제외 성분 포함'
                    assert actual.ingredients_raw and product['matched_ingredients'], '성분 연결 없음'
                    for matched in product['matched_ingredients']:
                        ingredient = canonical(matched['name'])
                        assert ingredient in candidates and ingredient in actual.ingredients, '성분 불일치'
                    link = urlparse(product['oliveyoung_url'])
                    assert link.scheme == 'https' and link.hostname == 'www.oliveyoung.co.kr', '구매 링크 오류'
                    assert parse_qs(link.query).get('goodsNo') == [actual.goods_no], '상품 링크 불일치'
        except (ValueError, AssertionError, KeyError) as exc:
            violations.append({'case_id': row['case_id'], 'error': str(exc)})
    report = {
        'evaluation_file': str(path), 'cases': len(rows),
        'completed': sum(row['status'] == 'completed' for row in rows),
        'cases_with_products': sum(bool(row.get('result', {}).get('products')) for row in rows),
        'failed_cases': [row['case_id'] for row in rows if row['status'] != 'completed'],
        'products_checked': checked_products, 'violations': violations,
        'manual_content_quality': '미평가: 목적·불편함 반영과 근거의 과학적 타당성은 별도 검수 필요',
    }
    out = output or ROOT / 'data/reports/evaluation-acceptance.json'
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return bool(violations)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('path', nargs='?', type=Path, default=ROOT / 'data/evaluation/results/baseline.jsonl')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    raise SystemExit(check(args.path, args.output))
