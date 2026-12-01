from sqlalchemy import select

from ai.catalog import RECOMMENDABLE_STATUSES, catalog_ingredient_ids, collected_product_issues, main_product_formulas
from ai.ingredients import canonical, ingredient_ids, split_formulas
from backend.schemas import PRODUCT_CATEGORIES
from backend.db import Product, product_dict


def _available_products(factory):
    with factory() as db:
        products = [p for p in db.scalars(select(Product).where(Product.status.in_(RECOMMENDABLE_STATUSES), Product.category.in_(PRODUCT_CATEGORIES), Product.sold_out.is_(False), Product.oliveyoung_rank.between(1, 100)))
                if p.ingredients_raw and p.ingredients and (p.category == 'set' or not p.ingredient_formulas and not split_formulas(p.ingredients_raw))
                and (p.status == 'verified' or not collected_product_issues(p))]
    for product in products:
        if product.category == 'set':
            product.ingredients = catalog_ingredient_ids(product)
        elif product.ingredients_raw:
            product.ingredients = sorted(set(product.ingredients) | set(catalog_ingredient_ids(product)))
    return products


def _fits(p, profile):
    excluded = {canonical(name) for name in profile.excluded_ingredients}
    return p.category == profile.product_category and not excluded.intersection(p.ingredients) and (
        profile.budget is None or p.price is not None and p.price <= profile.budget)


def recommend(factory, profile, candidates, mode='ingredients'):
    if profile.product_category is None:
        return []
    # Aliases for the same ingredient count once in both the condition and the badge.
    unique = {}
    for candidate in candidates:
        unique.setdefault(canonical(candidate.name), candidate)
    if not unique:
        return []
    output = []
    for p in _available_products(factory):
        if not _fits(p, profile):
            continue
        matched = [candidate for key, candidate in unique.items() if key in p.ingredients]
        if not matched or mode == 'ingredients' and len(matched) != len(unique):
            continue
        data = product_dict(p)
        data['matched_ingredients'] = [candidate.model_dump() for candidate in matched]
        data['matched_count'] = len(matched)
        data['recommended_count'] = len(unique)
        if p.category == 'set':
            data['matched_components'] = [{'label': item['label'], 'ingredients': [c.name for c in matched if canonical(c.name) in ingredient_ids(item['raw'])]}
                                          for item in main_product_formulas(p)]
            data['matched_components'] = [item for item in data['matched_components'] if item['ingredients']]
            data['reason'] = '세트 구성품별 전성분 일치: ' + '; '.join(item['label'] + ' — ' + ', '.join(item['ingredients']) for item in data['matched_components'])
        else:
            data['reason'] = f"{profile.primary_concern} 관련 자료에서 찾은 {', '.join(c.name for c in matched)} 성분이 수집된 본품 전성분에 포함되어 있습니다."
        price = p.price if p.price is not None else float('inf')
        order = (p.oliveyoung_rank, price, p.id) if mode == 'oliveyoung' else (price, p.goods_no, p.id)
        output.append((order, data))
    output.sort(key=lambda item: item[0])
    selected, seen = [], set()
    for _, product in output:
        if product['goods_no'] not in seen:
            selected.append(product)
            seen.add(product['goods_no'])
    return selected


def product_recommendations(factory, profile, candidates):
    lists = {mode: recommend(factory, profile, candidates, mode) for mode in ('ingredients', 'oliveyoung')}
    # Keep every selectable option available to comparison, download and session restore.
    products = list({product['id']: product for rows in lists.values() for product in rows}.values())
    return {'products': products, 'product_lists': lists,
            'product_notice': product_notice(factory, products, candidates, profile),
            'ingredient_coverage': product_coverage(factory, products, candidates, profile)}


def product_coverage(factory, products, candidates, profile):
    if profile.product_category is None:
        return []
    available = _available_products(factory)
    result = []
    for candidate in candidates:
        key = canonical(candidate.name)
        matching = [p for p in available if key in p.ingredients]
        category = [p for p in matching if p.category == profile.product_category]
        eligible = [p for p in category if _fits(p, profile)]
        shown = len({p['goods_no'] for p in products if any(canonical(item['name']) == key for item in p['matched_ingredients'])})
        if shown:
            status, message = 'matched', f'{shown}개 제품에 포함'
        elif not matching:
            status, message = 'no_product', '현재 연결 가능한 수집 제품이 없어요.'
        elif not category:
            status, message = 'no_category', '선택한 제형의 제품이 없어요.'
        elif not eligible:
            status, message = 'filtered', '예산·제외 성분 조건에 맞는 제품이 없어요.'
        else:
            status, message = 'not_shown', '같은 상품의 다른 옵션이 목록에 표시되었습니다.'
        result.append({'name': candidate.name, 'status': status, 'message': message,
                       'eligible_count': len({p.goods_no for p in eligible}), 'shown_count': shown})
    return result


def product_notice(factory, products, candidates, profile=None):
    if profile is not None and profile.product_category is None:
        return '가이드를 확인한 뒤 제형과 가격을 선택하면 제품 후보를 찾을 수 있어요.'
    if products:
        return '수집한 올리브영 스킨케어 TOP100 중 조건에 맞는 본품을 비교합니다. 성분 적합도는 추천 성분 전부 포함·가격 낮은 순, 올리브영 순위는 1개 이상 포함·판매순위순입니다. 가격·전성분·품절 여부는 수집 시점 기준입니다.'
    if not _available_products(factory):
        return '연결할 수 있는 제품 정보가 아직 준비되지 않았습니다. 메이크업 가이드는 저장할 수 있어요.'
    if not candidates:
        return '검색 자료에서 제품 전성분과 연결할 수 있는 성분을 확인하지 못했습니다. 가이드만 저장하거나 고민을 수정할 수 있어요.'
    return '추천 성분 중 하나 이상을 포함하면서 예산·제품군·제외 성분 조건을 만족하는 상품이 없습니다. 조건을 수정하거나 가이드만 저장하세요.'
