"""Structural checks for crawler records; these are not manual product review."""
import re
from urllib.parse import parse_qs, urlparse

from ai.ingredients import ingredient_ids, split_formulas
from backend.schemas import PRODUCT_CATEGORIES

RECOMMENDABLE_STATUSES = ('verified', 'collected')


def main_product_formulas(product):
    return [item for item in split_formulas(product.ingredients_raw)
            if not re.search(r'증정|사은품|샘플', item['label']) or '본품' in item['label']]


def catalog_ingredient_ids(product):
    if product.category == 'set':
        return sorted({key for item in main_product_formulas(product) for key in ingredient_ids(item['raw'])})
    return ingredient_ids(product.ingredients_raw)


def collected_product_issues(product):
    issues = []
    if product.category not in PRODUCT_CATEGORIES:
        issues.append('unsupported_category')
    for field in ('oliveyoung_url', 'ingredient_source_url'):
        url = urlparse(getattr(product, field) or '')
        if url.scheme != 'https' or url.hostname not in ('www.oliveyoung.co.kr', 'oliveyoung.co.kr') or parse_qs(url.query).get('goodsNo') != [product.goods_no]:
            issues.append(field + '_mismatch')
    if not re.fullmatch(r'A\d{12}', product.goods_no) or not product.id.startswith(product.goods_no + ':'):
        issues.append('product_id_mismatch')
    if product.price is None or product.price < 0:
        issues.append('missing_price')
    if not product.ingredients_raw.strip() or len(ingredient_ids(product.ingredients_raw)) < 2:
        issues.append('missing_ingredients')
    formulas = split_formulas(product.ingredients_raw)
    if product.category == 'set':
        if not main_product_formulas(product) or any(len(ingredient_ids(item['raw'])) < 2 for item in main_product_formulas(product)):
            issues.append('set_requires_review')
    else:
        if product.ingredient_formulas or formulas or product.ingredients_raw.count('■') > 1:
            issues.append('mixed_formulas')
        if re.search(r'\d+\s*종|세트|키트', product.name):
            issues.append('set_requires_review')
    return issues
