"""Verify the isolated experiment with its running real Gemma server."""
import json

from playwright.sync_api import expect, sync_playwright

from backend.config import ROOT


def main():
    folder = ROOT / 'data/experiments/gemma-2026-10-24/web'
    folder.mkdir(parents=True, exist_ok=True)
    report = {'model_expected': 'models/gemma-4-12B-it-4bit', 'url': 'http://127.0.0.1:8010'}
    with sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(viewport={'width':1440,'height':1000}, base_url=report['url'], accept_downloads=True)
        context.add_cookies([{'name':'on_derma_guest','value':'original-cookie-preserve-check','url':report['url']}])
        page = context.new_page()
        errors = []
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.goto('/')
        expect(page.get_by_text('Gemma 4 12B · 분리 실험 서버', exact=True)).to_be_visible()
        expect(page.get_by_role('button', name='내 가이드 만들기')).to_be_enabled()
        page.screenshot(path=str(folder/'home.png'))
        page.get_by_role('button', name='내 가이드 만들기').click()
        page.get_by_role('button', name='붉어짐', exact=True).click()
        page.get_by_role('button', name='다음 질문').click()
        page.get_by_label('화장할 때 불편한 점', exact=True).fill('붉은 기를 가리고 싶어요')
        page.get_by_role('button', name='다음 질문').click()
        for label in ['복합성','데일리','손']:
            page.get_by_role('button', name=label, exact=True).click()
        page.get_by_role('button', name='다음 질문').click()
        page.get_by_role('button', name='제외할 성분 없어요', exact=True).click()
        page.get_by_role('button', name='가이드 생성하기').click()
        expect(page.get_by_role('heading', name='나에게 맞는 메이크업')).to_be_visible(timeout=240000)
        key = page.evaluate("localStorage.getItem('on-derma-session')")

        def latest():
            data = page.request.get('/api/sessions/'+key).json()
            return [j['result'] for j in data['analyses'] if j['kind']=='analysis' and j['status']=='completed'][-1]

        initial = latest()
        assert initial['metrics']['model'] == report['model_expected']
        assert initial['products'] == [] and initial['profile']['product_category'] is None
        page.locator('#guide-makeup summary').first.click()
        page.screenshot(path=str(folder/'guide.png'))
        page.get_by_role('tab', name='제품·비교').click()
        page.get_by_role('button', name='크림', exact=True).click()
        page.get_by_role('button', name='50,000원 이하', exact=True).click()
        with page.expect_response('**/api/sessions/*/products'):
            page.get_by_role('button', name='이 조건으로 제품 찾기').click()
        expect(page.get_by_role('button', name='이 조건으로 제품 찾기')).to_be_enabled()
        updated = latest()
        assert updated['guide'] == initial['guide']
        assert all(x['price'] <= 50000 and x['status']=='verified' for x in updated['products'])
        page.reload()
        expect(page.get_by_role('heading', name='나에게 맞는 메이크업')).to_be_visible()
        with page.expect_download() as download:
            page.get_by_role('button', name='가이드 내려받기').click()
        download.value.save_as(folder/'ON-Derma-Gemma-guide.md')
        cookies = {c['name']: c['value'] for c in context.cookies()}
        assert 'on_derma_gemma_guest' in cookies
        assert cookies.get('on_derma_guest') == 'original-cookie-preserve-check'
        page.get_by_label('상담 메시지', exact=True).fill('첫 번째 단계의 바르는 순서를 현재 가이드에 있는 내용만으로 짧게 설명해줘')
        page.get_by_role('button', name='메시지 보내기').click()
        expect(page.locator('[class*=reply]').first).to_be_visible(timeout=240000)
        report.update(health=page.request.get('/api/health').json(), products=len(updated['products']),
                      guide=initial['guide'], metrics=initial['metrics'],
                      follow_up=page.locator('[class*=reply]').first.inner_text(),
                      original_cookie_preserved=True, new_cookie_name='on_derma_gemma_guest',
                      download=True, reload=True, javascript_errors=errors)
        page.screenshot(path=str(folder/'follow-up.png'))
        assert not errors
        context.close()
        browser.close()
    (folder/'verification.json').write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print(json.dumps({'products': report['products'], 'model':report['metrics']['model'],
                      'cookie_isolation':True, 'reload':True, 'download':True, 'javascript_errors':errors}, ensure_ascii=False))


if __name__ == '__main__':
    main()
