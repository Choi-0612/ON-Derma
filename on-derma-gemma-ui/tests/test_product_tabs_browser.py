from pathlib import Path

import pytest
from playwright.sync_api import expect

from backend.db import Product, now
import tests.test_browser as browser_tests
from tests.test_browser import browser_url, choose_products, survey


class BrowsingPipeline(browser_tests.BrowserPipeline):
    def __init__(self, factory):
        super().__init__(factory)
        with factory.begin() as db:
            for rank in range(10, 33):
                db.add(Product(id=f'browsing:{rank}', goods_no=f'browsing-{rank}', name=f'전체성분 후보 {rank}',
                    brand='탭 동작 시험', category='cream', price=40000-rank*500, oliveyoung_rank=rank,
                    ranking_checked_at=now(), ingredients_raw='정제수, 판테놀, 나이아신아마이드',
                    ingredients=['water', 'panthenol', 'niacinamide'], status='verified',
                    oliveyoung_url='https://www.oliveyoung.co.kr/'))

    def run(self, profile, progress, seed=42):
        result = super().run(profile, progress, seed)
        result['guide']['ingredient_candidates'].append({'name': '나이아신아마이드', 'reason': '두 성분 일치 표시를 검사하는 격리된 시험 자료', 'evidence_ids': ['skincare:fixture']})
        return result


@pytest.fixture
def browsing_url(monkeypatch, request):
    monkeypatch.setattr(browser_tests, 'BrowserPipeline', BrowsingPipeline)
    return request.getfixturevalue('browser_url')


@pytest.mark.parametrize('mobile', [False, True])
def test_product_tabs_sort_load_all_compare_and_restore(page, browsing_url, mobile):
    page.set_viewport_size({'width': 390, 'height': 844} if mobile else {'width': 1280, 'height': 900})
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    survey(page, browsing_url)
    page.get_by_role('button', name='가이드 생성하기').click()
    choose_products(page, budget=100000)
    fit = page.get_by_role('tabpanel', name='성분 적합도', exact=True)
    rank_tab = page.get_by_role('tab', name='올리브영 순위', exact=True)
    fit_tab = page.get_by_role('tab', name='성분 적합도', exact=True)
    expect(fit.get_by_role('article')).to_have_count(10)
    expect(fit.get_by_role('status')).to_have_text('전체 23개 중 10개 표시')
    expect(fit.get_by_role('article').first).to_have_attribute('aria-label', '전체성분 후보 32')
    expect(fit.get_by_text('추천 성분 2/2 포함', exact=True)).to_have_count(10)
    expect(page.get_by_text('추천 성분 전부 포함 · 가격 낮은 순', exact=True)).to_be_visible()
    fit_tab.focus()
    fit_tab.press('ArrowRight')
    expect(rank_tab).to_be_focused()
    expect(rank_tab).to_have_attribute('aria-selected', 'true')
    rank_tab.press('Home')
    expect(fit_tab).to_be_focused()
    output = Path(__file__).resolve().parents[1] / 'data/reports/product-tabs-2026-11-08'
    output.mkdir(parents=True, exist_ok=True)
    fit_tab.scroll_into_view_if_needed()
    page.screenshot(path=str(output / ('mobile-ingredients.png' if mobile else 'desktop-ingredients.png')))
    fit.get_by_role('button', name='제품 10개 더 보기', exact=True).click()
    expect(fit.get_by_role('article')).to_have_count(20)
    fit.get_by_role('button', name='제품 3개 더 보기', exact=True).click()
    expect(fit.get_by_role('article')).to_have_count(23)
    expect(fit.get_by_role('button', name='제품 10개 더 보기')).to_have_count(0)
    fit.get_by_role('article', name='전체성분 후보 10', exact=True).get_by_role('button', name='비교·저장에 담기', exact=True).click()
    rank_tab.click()
    ranked = page.get_by_role('tabpanel', name='올리브영 순위', exact=True)
    expect(ranked.get_by_role('status')).to_have_text('전체 25개 중 10개 표시')
    expect(ranked.get_by_role('article').first).to_have_attribute('aria-label', '시험용 상품 1')
    expect(ranked.get_by_role('article').first).to_contain_text('추천 성분 1/2 포함')
    expect(ranked.get_by_role('article').first).to_contain_text('올리브영 스킨케어 1위')
    rank_tab.scroll_into_view_if_needed()
    page.screenshot(path=str(output / ('mobile-oliveyoung.png' if mobile else 'desktop-oliveyoung.png')))
    ranked.get_by_role('article').first.get_by_role('button', name='비교·저장에 담기', exact=True).click()
    ranked.get_by_role('button', name='제품 10개 더 보기', exact=True).click()
    expect(ranked.get_by_role('article')).to_have_count(20)
    ranked.get_by_role('button', name='제품 5개 더 보기', exact=True).click()
    expect(ranked.get_by_role('article')).to_have_count(25)
    fit_tab.click()
    expect(fit.get_by_role('article')).to_have_count(23)
    comparison = page.get_by_role('table', name='선택한 제품 비교')
    expect(comparison).to_contain_text('전체성분 후보 10')
    expect(comparison).to_contain_text('시험용 상품 1')
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    page.reload()
    page.get_by_role('tab', name='제품·비교', exact=True).click()
    expect(fit.get_by_role('article')).to_have_count(10)
    expect(comparison).to_contain_text('전체성분 후보 10')
    expect(comparison).to_contain_text('시험용 상품 1')
    with page.expect_download() as event:
        page.get_by_role('button', name='가이드 내려받기').click()
    downloaded = Path(event.value.path()).read_text()
    assert '전체성분 후보 10' in downloaded and '시험용 상품 1' in downloaded
    choose_products(page, budget=0)
    expect(fit.get_by_role('article')).to_have_count(0)
    rank_tab.click()
    expect(ranked.get_by_role('article')).to_have_count(0)
    expect(page.get_by_role('heading', name='이번에는 제품 후보가 없어요.')).to_be_visible()
    assert not errors
