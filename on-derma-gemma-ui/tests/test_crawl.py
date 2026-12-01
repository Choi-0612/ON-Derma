import pytest

from scripts.crawl import goods_number, parse_product, product_links

# HTML fixture is synthetic and tests parsing, not a claim of live site access.
HTML = '''<html><head><title>테스트 크림 | 올리브영</title><script type="application/ld+json">{"@type":"Product","name":"테스트 크림","brand":{"name":"테스트"},"offers":{"price":"25,000"}}</script></head><body><table><tr><th>화장품법에 따라 기재해야 하는 모든 성분</th><td>정제수, 판테놀, 글리세린</td></tr><tr><th>내용물의 용량 또는 중량</th><td>50ml</td></tr></table></body></html>'''
URL = 'https://www.oliveyoung.co.kr/store/goods/getGoodsDetail.do?goodsNo=A000000190824'


def test_product_parser_and_missing_ingredients():
    row = parse_product(HTML, URL, 'cream')
    assert row['price'] == 25000 and row['volume'] == '50ml'
    assert 'panthenol' in row['ingredients']
    assert row['status'] == 'collected'
    missing = parse_product('<title>크림 | 올리브영</title>', URL, 'cream')
    assert missing['status'] == 'needs_review'


def test_set_is_not_auto_verified():
    row = parse_product(HTML.replace('테스트 크림', '테스트 크림 기획 세트'), URL, 'cream')
    assert row['status'] == 'needs_review'


def test_challenge_and_foreign_url():
    with pytest.raises(PermissionError):
        parse_product('<title>잠시만 기다려 주세요 - 올리브영</title>', URL, 'cream')
    with pytest.raises(ValueError):
        goods_number('https://example.org/?goodsNo=A000000190824')
    with pytest.raises(ValueError):
        goods_number('javascript://www.oliveyoung.co.kr/?goodsNo=A000000190824')
    assert len(product_links(f'<a href="{URL}">A</a><a href="{URL}">B</a><a href="https://example.org/">C</a>', URL)) == 1


def test_current_product_elements_and_discontinued_page():
    html = '<title>제품 | 올리브영</title><span data-qa-name="text-product-title">현재 크림</span><button class="TopUtils_btn-brand__abc">브랜드</button><span data-qa-name="text-product-original-price">30,000원</span><span data-qa-name="text-product-discount-price">18,900원</span>'
    row = parse_product(html, URL, 'cream')
    assert (row['name'], row['brand'], row['price']) == ('현재 크림', '브랜드', 18900)
    with pytest.raises(ValueError):
        parse_product('<title>올리브영 온라인몰</title><p>상품을 찾을 수 없어요</p>', URL, 'cream')


def test_bundle_formulas_stay_separate():
    html = HTML.replace('정제수, 판테놀, 글리세린', '[본품] 정제수, 판테놀 [증정 세럼] 정제수, 향료')
    row = parse_product(html, URL, 'cream')
    assert row['ingredients'] == [] and len(row['ingredient_formulas']) == 2
    selected = parse_product(html, URL, 'cream', variant='본품')
    assert 'panthenol' in selected['ingredients'] and 'fragrance' not in selected['ingredients']
