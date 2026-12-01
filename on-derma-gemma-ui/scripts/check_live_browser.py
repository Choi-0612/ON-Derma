"""Exercise the running service with real local AI and verified catalog products."""
import argparse
import json
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

from backend.config import ROOT


def check(url, require_products=True):
    output = ROOT / 'data/reports'
    output.mkdir(parents=True, exist_ok=True)
    (output / 'chat-redesign').mkdir(exist_ok=True)
    report = {}
    with sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(viewport={'width': 1440, 'height': 1000}, base_url=url, accept_downloads=True)
        page = context.new_page()
        errors = []
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.goto(url)
        expect(page.get_by_role('button', name='내 가이드 만들기')).to_be_enabled(timeout=30000)
        page.screenshot(path=str(output / 'final-entry.png'))
        page.get_by_role('button', name='내 가이드 만들기').click()
        page.get_by_role('button', name='붉어짐', exact=True).click()
        page.get_by_role('button', name='다음 질문').click()
        page.get_by_label('화장할 때 불편한 점', exact=True).fill('붉은 기를 가리고 싶어요')
        page.get_by_role('button', name='다음 질문').click()
        for label in ('복합성', '데일리', '손'):
            page.get_by_role('button', name=label, exact=True).click()
        page.get_by_role('button', name='다음 질문').click()
        page.get_by_role('button', name='제외할 성분 없어요', exact=True).click()
        assert page.get_by_role('button', name='크림', exact=True).count() == 0
        page.screenshot(path=str(output / 'guide-first-review.png'))
        page.get_by_role('button', name='가이드 생성하기').click()
        expect(page.get_by_role('heading', name='나에게 맞는 메이크업')).to_be_visible(timeout=180000)
        key = page.evaluate("localStorage.getItem('on-derma-session')")

        def result():
            session = page.request.get(f'/api/sessions/{key}').json()
            return [job for job in session['analyses'] if job['kind'] == 'analysis' and job['status'] == 'completed'][-1]['result']

        guide_only = result()
        assert guide_only['profile']['product_category'] is None and not guide_only['products']
        report['guide_before_product_selection'] = True
        page.locator('#guide-makeup summary').first.click()
        page.locator('#guide-makeup').screenshot(path=str(output / 'guide-first-makeup.png'))
        page.get_by_role('tab', name='스킨케어').click()
        page.locator('#guide-skincare').screenshot(path=str(output / 'guide-first-skincare.png'))
        page.get_by_role('tab', name='제품·비교').click()
        expect(page.get_by_role('button', name='이 조건으로 제품 찾기')).to_be_disabled()
        page.locator('#guide-products').screenshot(path=str(output / 'guide-first-picker.png'))
        page.get_by_role('button', name='크림', exact=True).click()
        page.get_by_role('button', name='50,000원 이하', exact=True).click()
        with page.expect_response('**/api/sessions/*/products'):
            page.get_by_role('button', name='이 조건으로 제품 찾기').click()
        expect(page.get_by_role('button', name='이 조건으로 제품 찾기')).to_be_enabled()
        initial = result()
        assert initial['guide'] == guide_only['guide']
        page.locator('[class*=productGrid]').scroll_into_view_if_needed()
        page.wait_for_function("Array.from(document.querySelectorAll('[class*=productGrid] img')).every(image => image.complete)", timeout=30000)
        page.locator('[class*=productGrid]').screenshot(path=str(output / 'guide-first-products.png'))
        report['initial_products'] = [product['goods_no'] for product in initial['products']]
        if require_products:
            assert initial['products'], '검수한 실제 상품이 표시되지 않았습니다.'
        report['product_notice'] = initial['product_notice']
        assert all(product['price'] <= 50000 and product['status'] == 'verified' for product in initial['products'])
        page.screenshot(path=str(output / 'chat-redesign/live-result-desktop.png'))
        page.get_by_role('tab', name='제품·비교').click()
        for _ in range(min(2, len(initial['products']))):
            page.get_by_role('button', name='비교·저장에 담기', exact=True).first.click()
        page.reload()
        expect(page.get_by_role('heading', name='나에게 맞는 메이크업')).to_be_visible()
        page.get_by_role('tab', name='제품·비교').click()
        assert page.get_by_role('button', name='✓ 선택됨', exact=True).count() == min(2, len(initial['products']))
        page.get_by_role('heading', name='조건에 맞는 제품 후보').scroll_into_view_if_needed()
        page.screenshot(path=str(output / 'final-products.png'))
        with page.expect_download() as download:
            page.get_by_role('button', name='가이드 내려받기').click()
        text = Path(download.value.path()).read_text()
        assert 'ON.Derma' in text and initial['guide']['makeup_steps'][0]['method'] in text
        if initial['products']:
            assert initial['products'][0]['name'] in text
        report['download'] = download.value.suggested_filename
        page.get_by_role('tab', name='제품·비교').click()
        page.get_by_role('button', name='20,000원 이하').click()
        with page.expect_response('**/api/sessions/*/products'):
            page.get_by_role('button', name='이 조건으로 제품 찾기').click()
        expect(page.get_by_role('button', name='이 조건으로 제품 찾기')).to_be_enabled()
        updated = result()
        assert updated['guide'] == initial['guide'] and updated['profile']['budget'] == 20000
        assert all(product['price'] <= 20000 for product in updated['products'])
        page.locator('#guide-products').screenshot(path=str(output / 'guide-first-budget-result.png'))
        (output / 'guide-first-results.json').write_text(json.dumps({'guide_only': guide_only, 'initial': initial, 'updated': updated}, ensure_ascii=False, indent=2))
        report['budget_update_products'] = [product['goods_no'] for product in updated['products']]
        page.get_by_label('상담 메시지', exact=True).fill('첫 번째 단계에서 손을 어떻게 움직이는지 설명해줘')
        page.get_by_role('button', name='메시지 보내기').click()
        expect(page.locator('[class*=reply]').first).to_be_visible(timeout=180000)
        assert not page.locator('[class*=error]').count()
        report['follow_up'] = page.locator('[class*=reply]').first.inner_text()
        page.set_viewport_size({'width': 390, 'height': 844})
        assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
        page.screenshot(path=str(output / 'final-mobile.png'))
        report['javascript_errors'] = errors
        assert not errors
        context.close()
        browser.close()
    (output / 'live-web-verification.json').write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--base-url', default='http://127.0.0.1:8000')
    parser.add_argument('--allow-empty-products', action='store_true', help='상품 후보가 없는 경우의 가이드 저장·조건 수정 흐름도 검사')
    args = parser.parse_args()
    check(args.base_url, require_products=not args.allow_empty_products)
