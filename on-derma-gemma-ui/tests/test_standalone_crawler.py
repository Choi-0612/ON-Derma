import asyncio
import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

from standalone import oliveyoung_skincare_crawler as crawler
from tests.test_crawl import HTML, URL


def test_visible_sale_price_and_separate_formulas():
    html = HTML.replace('</body>', '<span data-qa-name="text-product-discount-price">18,900원</span></body>')
    html = html.replace('정제수, 판테놀, 글리세린', '[본품] 정제수, 판테놀, 1,2-헥산다이올 [증정] 정제수, 향료')
    mixed = crawler.parse_product(html, URL, 'cream')
    assert mixed['price'] == 18900  # JSON-LD still says 25,000.
    assert mixed['ingredients'] == [] and len(mixed['ingredient_formulas']) == 2
    assert mixed['status'] == 'needs_review'
    main = crawler.parse_product(html, URL, 'cream', '본품')
    assert set(main['ingredients']) == {'정제수', '판테놀', '1,2-헥산다이올'}
    assert main['id'] != mixed['id']
    with pytest.raises(ValueError, match='구분'):
        crawler.parse_product(html, URL, 'cream', '없는 옵션')


def test_access_guard_and_json_snapshots(tmp_path):
    with pytest.raises(PermissionError):
        crawler.parse_product('<title>Just a moment</title>', URL, 'cream')
    with pytest.raises(ValueError):
        crawler.goods_number('https://example.org/?goodsNo=A000000190824')
    row = crawler.parse_product(HTML, URL, 'cream')
    products = {row['id']: row}
    crawler.save(tmp_path, products, {'failed': []})
    row['price'] = 19000
    crawler.save(tmp_path, products, {'failed': []})
    rows = json.loads((tmp_path / 'products.json').read_text())
    assert len(rows) == 1 and rows[0]['price'] == 19000
    assert json.loads((tmp_path / 'products.jsonl').read_text()) == rows[0]
    assert not list(tmp_path.glob('*.tmp'))


def test_sun_protection_title_does_not_trigger_access_guard():
    title = '[자외선차단+스킨케어] 아이디얼포맨 선 올인원 140ml | 올리브영'
    html = HTML.replace('테스트 크림 | 올리브영', title)
    row = crawler.parse_product(html, URL.replace('A000000190824', 'A000000222772'), 'lotion')
    assert row['goods_no'] == 'A000000222772'
    assert row['ingredients_raw'] and row['price'] == 25000


@pytest.mark.parametrize('title', ['Just a moment...', '잠시만 기다려 주세요', '접근 제한', '접속 확인', '접근차단', 'ACCESS DENIED', 'Access Restricted', 'Forbidden'])
def test_explicit_access_titles_are_still_blocked(title):
    with pytest.raises(PermissionError):
        crawler.parse_product(f'<title>{title}</title>', URL, 'lotion')


def test_challenge_form_is_blocked_even_with_product_title():
    with pytest.raises(PermissionError):
        crawler.parse_product(HTML.replace('</body>', '<form id="challenge-form"></form></body>'), URL, 'cream')


def test_access_diagnostic_preserves_page_and_failed_url(tmp_path):
    class BlockedPage:
        url = URL

        async def title(self):
            return 'Access Denied'

        async def content(self):
            return '<title>Access Denied</title><p>접근 확인</p>'

    diagnostic = asyncio.run(crawler.access_diagnostic(BlockedPage(), tmp_path, PermissionError('HTTP 403')))
    assert diagnostic['url'] == URL and diagnostic['title'] == 'Access Denied'
    assert diagnostic['reason'] == 'HTTP 403'
    assert Path(diagnostic['html_file']).read_text(encoding='utf-8') == '<title>Access Denied</title><p>접근 확인</p>'
    crawler.save(tmp_path, {}, {'access_limited': True, 'failed': [diagnostic]})
    report = json.loads((tmp_path / 'crawl-report.json').read_text(encoding='utf-8'))
    assert report['failed'][0] == diagnostic


def test_category_links_exclude_recently_viewed_other_products():
    other = URL.replace('A000000190824', 'A000000261321')
    html = f'<aside><a href="{other}">최근 본 세럼</a></aside><ul class="cate_prd_list"><li><a href="{URL}">크림</a></li></ul>'
    assert crawler.product_links(html, URL) == [URL]


def test_copied_script_has_no_project_dependency(tmp_path):
    script = tmp_path / 'crawler.py'
    shutil.copyfile(Path(crawler.__file__), script)
    result = subprocess.run([sys.executable, str(script), '--help'], cwd=tmp_path, capture_output=True, text=True, check=True)
    assert '--categories' in result.stdout and '--variant' in result.stdout


def test_default_command_selects_all_categories_without_limits(monkeypatch):
    captured = []
    async def capture(args):
        captured.append(args)
    monkeypatch.setattr(crawler, 'run', capture)
    monkeypatch.setattr(sys, 'argv', ['crawler.py'])
    crawler.main()
    assert captured[0].categories == list(crawler.CATEGORIES)
    assert captured[0].limit is None and captured[0].pages is None


class ListControl:
    def __init__(self, page, available):
        self.page, self.available = page, available
        self.first = self

    async def count(self):
        return int(self.available)

    async def is_visible(self):
        return self.available

    async def click(self):
        if not self.page.repeat:
            self.page.index += 1


class ListPage:
    """Only list navigation is simulated; no retail requests are made."""
    def __init__(self, mode='numbered', repeat=False):
        self.mode, self.repeat, self.index = mode, repeat, 0

    async def goto(self, *args, **kwargs):
        self.index = 0

    async def title(self):
        return '스킨케어 상품 목록'

    async def wait_for_timeout(self, milliseconds):
        pass

    async def content(self):
        numbers = range(self.index * 20 + 1, (self.index + 1) * 20 + 1)
        return '<ul class="cate_prd_list">' + ''.join(f'<a href="{crawler.DETAIL}A{number:012d}">상품</a>' for number in numbers) + '</ul>'

    def locator(self, selector):
        return ListControl(self, self.mode == 'numbered' and self.index < 6 and f'"{self.index + 2}"' in selector)

    def get_by_role(self, role, **kwargs):
        available = (self.mode == 'more' and role == 'button') or (self.mode == 'next' and role == 'link')
        return ListControl(self, available and self.index < 6)

    async def evaluate(self, script):
        if self.mode == 'scroll' and self.index < 6:
            self.index += 1


@pytest.mark.parametrize('mode', ['numbered', 'next', 'more', 'scroll'])
def test_unlimited_discovery_continues_past_old_page_and_product_limits(mode):
    urls, summary = asyncio.run(crawler.discover(ListPage(mode), URL, None, None, {}, False))
    assert len(urls) == 140 and len(set(urls)) == 140
    assert summary['list_pages'] == 7 and summary['stop_reason'] == 'no_next_control'


@pytest.mark.parametrize('pages,limit,count,reason', [(None, 25, 25, 'requested_limit'), (2, None, 40, 'requested_pages')])
def test_explicit_limits_are_still_optional(pages, limit, count, reason):
    urls, summary = asyncio.run(crawler.discover(ListPage(), URL, pages, limit, {}, False))
    assert len(urls) == count and summary['stop_reason'] == reason


def test_repeated_list_stops_and_resume_skips_saved_products():
    page = ListPage(repeat=True)
    urls, summary = asyncio.run(crawler.discover(page, URL, None, None, {}, False))
    assert len(urls) == 20 and summary['stop_reason'] == 'repeated_list'
    products = {'saved': {'goods_no': 'A000000000001', 'ingredients_raw': '정제수', 'price': 1000}}
    urls, _ = asyncio.run(crawler.discover(ListPage(), URL, None, None, products, False))
    assert len(urls) == 139 and crawler.DETAIL + 'A000000000001' not in urls
    urls, _ = asyncio.run(crawler.discover(ListPage(), URL, None, None, products, True))
    assert len(urls) == 140


@pytest.mark.parametrize('timestamp,expected', [
    ('2026-10-10T09:00:00+09:00', '2026-10-10T00:00:00'),
    ('2026-10-10T00:00:00', '2026-10-10T00:00:00'),
])
def test_service_import_preserves_collection_time(tmp_path, monkeypatch, timestamp, expected):
    from scripts import products
    from backend.db import Product, make_database
    row = crawler.parse_product(HTML, URL, 'cream')
    row.update(checked_at=timestamp, status='verified')
    source = tmp_path / 'products.json'
    source.write_text(json.dumps([row]))
    monkeypatch.setattr(products.settings, 'storage_path', tmp_path)
    monkeypatch.setattr(sys, 'argv', ['products', 'import', '--file', str(source)])
    products.main()
    with make_database(tmp_path / 'on_derma.sqlite')() as db:
        stored = db.get(Product, row['id'])
        assert stored.checked_at.isoformat() == expected
        assert stored.status == 'needs_review' and 'panthenol' in stored.ingredients
