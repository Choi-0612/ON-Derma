"""Real browser + real API, with an explicitly isolated test-only AI double."""
import re
import socket
import threading
import time
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlparse

import pytest
from playwright.sync_api import expect
import uvicorn

from backend.main import create_app
from backend.db import Product, now
from tests.conftest import TestPipeline
from tests.test_oauth import oauth_config, provider_http, signing
from backend.config import settings


class BrowserPipeline(TestPipeline):
    def __init__(self, factory):
        super().__init__(factory)
        with factory.begin() as db:
            for i in (1, 2):
                db.add(Product(id=f'fixture:{i}', goods_no=f'fixture-{i}', oliveyoung_rank=i, ranking_checked_at=now(), name=f'시험용 상품 {i}', brand='브라우저 시험', category='cream',
                    volume='50ml', price=20000 + i * 1000, image_url='/missing-fixture-image.png' if i == 1 else '',
                    oliveyoung_url='https://www.oliveyoung.co.kr/', checked_at=now(), ingredients_raw='정제수, 판테놀',
                    ingredients=['water', 'panthenol'], ingredient_source_url='https://www.oliveyoung.co.kr/', status='verified'))

            for category in ('serum', 'toner', 'lotion', 'mist_oil', 'set'):
                raw = '[토너]정제수, 판테놀 [로션]정제수, 판테놀' if category == 'set' else '정제수, 판테놀'
                db.add(Product(id=f'fixture:{category}', goods_no=f'fixture-{category}', oliveyoung_rank=20, ranking_checked_at=now(), name=f'시험용 {category}', category=category,
                    price=20000, oliveyoung_url='https://www.oliveyoung.co.kr/', ingredients_raw=raw,
                    ingredients=['water', 'panthenol'], status='verified'))

    def run(self, profile, progress, seed=42):
        result = super().run(profile, progress, seed=seed)
        result['products'] = [{
            'id': f'fixture:{i}', 'name': f'시험용 상품 {i}', 'brand': '브라우저 시험', 'category': 'cream',
            'volume': '50ml', 'variant': '', 'price': 20000 + i * 1000, 'image_url': '/missing-fixture-image.png' if i == 1 else '',
            'oliveyoung_url': 'https://www.oliveyoung.co.kr/', 'checked_at': '2026-10-09T12:00:00',
            'ingredients_raw': '정제수, 판테놀', 'ingredient_source_url': 'https://www.oliveyoung.co.kr/',
            'matched_ingredients': [{'name': '판테놀', 'reason': '시험용 성분 표시', 'evidence_ids': ['skincare:fixture']}],
            'reason': '제품 카드와 비교 UI만 검사하는 격리된 시험 데이터',
        } for i in (1, 2)]
        result['guide']['care_goals'] = ['시험용 보습 방향']
        result['guide']['ingredient_candidates'] = [{'name': '판테놀', 'reason': '성분 카드의 표시·근거 연결을 확인하는 시험용 문장', 'evidence_ids': ['skincare:fixture']}]
        result['evidence'] = [
            {'record_id': 'makeup:test', 'dataset': 'makeup', 'question': '시험용 메이크업 질문', 'answer': '메이크업 근거 이동을 확인하는 시험용 자료', 'sources': [], 'quality_status': 'usable'},
            {'record_id': 'skincare:fixture', 'dataset': 'skincare', 'question': '시험용 스킨케어 질문', 'answer': '성분 카드 연결을 확인하는 시험용 자료', 'sources': [], 'quality_status': 'usable'},
        ]
        if profile.product_category is None or profile.budget == 0:
            result['products'] = []
            result['product_notice'] = '조건을 만족하는 시험용 상품이 없습니다.'
        return result


@pytest.fixture
def browser_url(tmp_path):
    app = create_app(tmp_path / 'browser.sqlite', pipeline_factory=BrowserPipeline, ai_enabled=True)
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, host='127.0.0.1', port=port, log_level='error'))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    for _ in range(100):
        if server.started and app.state.runtime['state'] == 'ready':
            break
        time.sleep(0.02)
    yield f'http://127.0.0.1:{port}'
    server.should_exit = True
    thread.join(timeout=10)


def survey(page, url):
    page.goto(url)
    page.get_by_role('button', name='내 가이드 만들기').click()
    page.get_by_role('button', name='붉어짐', exact=True).click()
    page.get_by_role('button', name='다음 질문').click()
    page.get_by_label('화장할 때 불편한 점', exact=True).fill('화장이 들떠요')
    page.get_by_role('button', name='다음 질문').click()
    for name in ['복합성', '데일리', '퍼프']:
        page.get_by_role('button', name=name, exact=True).click()
    page.get_by_role('button', name='다음 질문').click()
    page.get_by_role('button', name='제외할 성분 없어요', exact=True).click()
    expect(page.get_by_role('heading', name='이 조건으로 가이드를 만들까요?')).to_be_visible()


def choose_products(page, budget=30000):
    page.get_by_role('tab', name='제품·비교').click()
    if not page.get_by_role('button', name='크림', exact=True).is_visible():
        page.get_by_role('button', name='제품 조건 변경', exact=True).click()
    page.get_by_role('button', name='크림', exact=True).click()
    page.get_by_label('직접 입력한 예산', exact=True).fill(str(budget))
    page.get_by_role('button', name='이 조건으로 제품 찾기', exact=True).click()
    if budget:
        expect(page.get_by_role('button', name='비교·저장에 담기', exact=True).first).to_be_visible()
    else:
        expect(page.get_by_role('heading', name='이번에는 제품 후보가 없어요.')).to_be_visible()


def test_chat_flow_reload_edit_download_and_followup(page, browser_url):
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    survey(page, browser_url)
    page.reload()
    expect(page.get_by_role('heading', name='이 조건으로 가이드를 만들까요?')).to_be_visible()
    page.get_by_role('button', name='목적 수정', exact=True).click()
    page.get_by_role('button', name='비즈니스/공식행사').click()
    expect(page.get_by_role('heading', name='이 조건으로 가이드를 만들까요?')).to_be_visible()
    page.get_by_role('button', name='가이드 생성하기').click()
    expect(page.get_by_role('heading', name='나에게 맞는 메이크업')).to_be_visible(timeout=15000)
    page.reload()
    expect(page.get_by_role('heading', name='나에게 맞는 메이크업')).to_be_visible()
    choose_products(page)
    for _ in range(2):
        page.get_by_role('button', name='비교·저장에 담기', exact=True).first.click()
    expect(page.get_by_role('table', name='선택한 제품 비교')).to_be_visible()
    page.reload()
    page.get_by_role('tab', name='제품·비교').click()
    expect(page.get_by_role('table', name='선택한 제품 비교')).to_be_visible()
    expect(page.get_by_text('추천 이유·전성분 확인', exact=True)).to_have_count(0)
    expect(page.get_by_text('정제수, 판테놀', exact=True)).to_have_count(0)
    with page.expect_download() as event:
        page.get_by_role('button', name='가이드 내려받기').click()
    assert event.value.suggested_filename == 'ON-Derma-guide.md'
    assert '시험용 상품 1' in Path(event.value.path()).read_text()
    page.get_by_label('상담 메시지', exact=True).fill('퍼프 사용법 알려줘')
    page.get_by_role('button', name='메시지 보내기').click()
    expect(page.get_by_text('현재 가이드의 퍼프 사용법을 설명합니다.', exact=True)).to_be_visible(timeout=15000)
    assert not errors


def test_mobile_survey_no_horizontal_overflow(page, browser_url):
    page.set_viewport_size({'width': 390, 'height': 844})
    survey(page, browser_url)
    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')


def test_recent_consultation_returns_to_review_and_preserves_edits(page, browser_url):
    survey(page, browser_url)
    page.get_by_role('button', name='ON.Derma', exact=True).click()
    page.get_by_role('button', name='나의 피부 상담').click()
    expect(page.get_by_role('heading', name='이 조건으로 가이드를 만들까요?')).to_be_visible()
    page.get_by_role('button', name='가이드 생성하기').click()
    expect(page.get_by_role('heading', name='나에게 맞는 메이크업')).to_be_visible(timeout=15000)
    page.get_by_role('button', name='문진·제외 성분 수정').click()
    page.get_by_role('button', name='목적 수정', exact=True).click()
    page.get_by_role('button', name='비즈니스/공식행사').click()
    page.reload()
    expect(page.get_by_role('heading', name='이 조건으로 가이드를 만들까요?')).to_be_visible()
    expect(page.get_by_text('비즈니스/공식행사', exact=True)).to_be_visible()


def test_real_account_signup_login_logout_and_consultation_restore(page, browser_url):
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    survey(page, browser_url)
    page.get_by_role('button', name='로그인', exact=True).click()
    expect(page.get_by_role('heading', name='다시 만나 반가워요.')).to_be_visible()
    page.get_by_role('button', name='회원가입', exact=True).click()
    page.get_by_label('닉네임', exact=True).fill('테스트더마')
    page.get_by_label('이메일', exact=True).fill('ui@example.test')
    page.get_by_label('비밀번호', exact=True).fill('test-ui-password')
    page.get_by_label('비밀번호 확인', exact=True).fill('not-matching')
    page.get_by_role('button', name='가입하고 시작하기').click()
    expect(page.get_by_role('alert')).to_contain_text('일치하지 않습니다')
    page.get_by_label('비밀번호 확인', exact=True).fill('test-ui-password')
    page.get_by_role('button', name='가입하고 시작하기').click()
    expect(page.get_by_role('button', name='계정 메뉴', exact=True)).to_contain_text('테스트더마')
    expect(page.get_by_role('heading', name='이 조건으로 가이드를 만들까요?')).to_be_visible()
    page.reload()
    expect(page.get_by_role('button', name='계정 메뉴', exact=True)).to_contain_text('테스트더마')
    page.get_by_role('button', name='계정 메뉴', exact=True).click()
    page.get_by_role('button', name='로그아웃', exact=True).click()
    expect(page.get_by_role('button', name='내 가이드 만들기')).to_be_visible()
    page.get_by_role('button', name='로그인', exact=True).click()
    page.get_by_label('이메일', exact=True).fill('ui@example.test')
    page.get_by_label('비밀번호', exact=True).fill('wrong-password')
    page.get_by_role('button', name='로그인하고 이어가기').click()
    expect(page.get_by_role('alert')).to_contain_text('맞지 않습니다')
    page.get_by_role('button', name='비밀번호 보기', exact=True).click()
    expect(page.get_by_label('비밀번호', exact=True)).to_have_attribute('type', 'text')
    page.get_by_label('비밀번호', exact=True).fill('test-ui-password')
    page.get_by_role('button', name='로그인하고 이어가기').click()
    expect(page.get_by_role('heading', name='이 조건으로 가이드를 만들까요?')).to_be_visible()
    assert not errors


def test_auth_direct_link_guest_return_and_mobile_layout(page, browser_url):
    page.set_viewport_size({'width': 390, 'height': 844})
    page.goto(browser_url + '/?view=login')
    expect(page.get_by_role('heading', name='다시 만나 반가워요.')).to_be_visible()
    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
    page.get_by_role('button', name='회원가입', exact=True).click()
    expect(page.get_by_label('비밀번호 확인', exact=True)).to_be_visible()
    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
    page.go_back()
    expect(page.get_by_role('heading', name='다시 만나 반가워요.')).to_be_visible()
    page.get_by_role('button', name='로그인 없이 이용하기').click()
    expect(page.get_by_role('button', name='내 가이드 만들기')).to_be_visible()
    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')


def test_empty_products_can_save_guide_and_review_conditions(page, browser_url):
    survey(page, browser_url)
    page.get_by_role('button', name='가이드 생성하기').click()
    choose_products(page, budget=0)
    expect(page.get_by_role('heading', name='이번에는 제품 후보가 없어요.')).to_be_visible()
    with page.expect_download() as event:
        page.get_by_role('button', name='가이드 내려받기').click()
    assert event.value.suggested_filename == 'ON-Derma-guide.md'
    page.get_by_role('button', name='제품 조건 바꾸기', exact=True).click()
    expect(page.get_by_role('form', name='제품 조건 선택')).to_be_visible()
    expect(page.get_by_role('button', name='크림', exact=True)).to_be_visible()


@pytest.mark.parametrize('provider,label', [('kakao', '카카오'), ('naver', '네이버'), ('google', 'Google')])
def test_oauth_browser_redirect_restores_guest_survey_and_relogin(page, browser_url, oauth_config, provider_http, monkeypatch, provider, label):
    """Real frontend/callback/DB, with an explicitly mocked provider consent page."""
    monkeypatch.setattr(settings, 'oauth_base_url', browser_url)
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))

    def consent(route):
        params = {key: values[0] for key, values in parse_qs(urlparse(route.request.url).query).items()}
        provider_http.update(state=params['state'], nonce=params.get('nonce'))
        callback = params['redirect_uri'] + '?' + urlencode({'state': params['state'], 'code': 'fixture-code'})
        route.fulfill(content_type='text/html; charset=utf-8', body=f'<p>Isolated test provider. No real account login.</p><a href="{callback}">시험 인증 승인</a>')

    page.route({'kakao': 'https://kauth.kakao.com/oauth/authorize*', 'naver': 'https://nid.naver.com/oauth2.0/authorize*', 'google': 'https://accounts.google.com/o/oauth2/v2/auth*'}[provider], consent)
    survey(page, browser_url)
    page.get_by_role('button', name='로그인', exact=True).click()
    page.get_by_role('button', name=label + '로 계속하기').click()
    page.get_by_role('link', name='시험 인증 승인').click()
    expect(page.get_by_role('button', name='계정 메뉴', exact=True)).to_contain_text('더마')
    expect(page.get_by_role('heading', name='이 조건으로 가이드를 만들까요?')).to_be_visible()
    page.reload()
    expect(page.get_by_role('heading', name='이 조건으로 가이드를 만들까요?')).to_be_visible()
    page.get_by_role('button', name='계정 메뉴', exact=True).click()
    page.get_by_role('button', name='닉네임 변경', exact=True).click()
    dialog = page.get_by_role('dialog', name='닉네임 변경')
    expect(dialog).to_be_visible()
    field = dialog.get_by_label('닉네임', exact=True)
    expect(field).to_be_focused()
    field.fill('   ')
    expect(dialog.get_by_role('button', name='저장하기')).to_be_disabled()
    field.fill('온더마닉네임')
    if provider == 'kakao':
        def fail_update(route):
            if route.request.method == 'PATCH':
                route.fulfill(status=503, json={'detail': '시험용 저장 실패'})
            else:
                route.continue_()
        page.route('**/api/auth/me', fail_update)
        dialog.get_by_role('button', name='저장하기').click()
        expect(dialog.get_by_role('alert')).to_contain_text('시험용 저장 실패')
        expect(field).to_have_value('온더마닉네임')
        page.unroute('**/api/auth/me', fail_update)
    dialog.get_by_role('button', name='저장하기').click()
    expect(dialog).not_to_be_visible()
    expect(page.get_by_role('button', name='계정 메뉴', exact=True)).to_contain_text('온더마닉네임')
    page.reload()
    expect(page.get_by_role('button', name='계정 메뉴', exact=True)).to_contain_text('온더마닉네임')
    page.set_viewport_size({'width': 390, 'height': 844})
    page.get_by_role('button', name='계정 메뉴', exact=True).click()
    page.get_by_role('button', name='닉네임 변경', exact=True).click()
    field.fill('취소할이름')
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
    dialog.get_by_role('button', name='취소', exact=True).click()
    expect(page.get_by_role('button', name='계정 메뉴', exact=True)).to_contain_text('온더마닉네임')
    page.get_by_role('button', name='계정 메뉴', exact=True).click()
    page.get_by_role('button', name='로그아웃', exact=True).click()
    expect(page.get_by_role('button', name='내 가이드 만들기')).to_be_visible()
    page.get_by_role('button', name='로그인', exact=True).click()
    page.get_by_role('button', name=label + '로 계속하기').click()
    page.get_by_role('link', name='시험 인증 승인').click()
    expect(page.get_by_role('heading', name='이 조건으로 가이드를 만들까요?')).to_be_visible()
    expect(page.get_by_role('button', name='계정 메뉴', exact=True)).to_contain_text('온더마닉네임')
    assert not errors


def test_oauth_unconfigured_buttons_and_cancel_error_are_clear_on_mobile(page, browser_url, monkeypatch):
    for provider in ('kakao', 'naver', 'google'):
        monkeypatch.setattr(settings, provider + '_client_id', '')
        monkeypatch.setattr(settings, provider + '_client_secret', '')
    page.set_viewport_size({'width': 390, 'height': 844})
    page.goto(browser_url + '/?view=login&oauth_error=cancelled')
    expect(page.get_by_role('alert')).to_contain_text('취소되었습니다')
    for label in ('카카오', '네이버', 'Google'):
        expect(page.get_by_role('button', name=label + '로 계속하기')).to_be_disabled()
    assert page.locator('[aria-label="간편 로그인"] img').evaluate_all('(images) => images.length === 3 && images.every(img => img.complete && img.naturalWidth > 0)')
    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
    page.get_by_role('button', name='회원가입', exact=True).click()
    expect(page.get_by_role('alert')).not_to_be_visible()

    page.goto(browser_url + '/?view=login&oauth_error=untrusted-external-text')
    expect(page.get_by_role('heading', name='다시 만나 반가워요.')).to_be_visible()
    expect(page.get_by_role('alert')).not_to_be_visible()


def test_all_concerns_primary_selection_and_previous_answer(page, browser_url):
    page.goto(browser_url)
    page.get_by_role('button', name='내 가이드 만들기').click()
    for label in ('붉어짐', '민감성', '모공', '여드름', '색소침착', '주름', '탄력'):
        page.get_by_role('button', name=label, exact=True).click()
    expect(page.get_by_role('button', name='여드름', exact=True)).to_have_attribute('aria-pressed', 'true')
    page.get_by_label('가장 중요한 고민').select_option('모공')
    page.get_by_role('button', name='모공', exact=True).click()
    expect(page.get_by_label('가장 중요한 고민')).to_have_value('붉어짐')
    page.get_by_role('button', name='모공', exact=True).click()
    page.get_by_label('가장 중요한 고민').select_option('모공')
    page.get_by_role('button', name='다음 질문').click()
    page.get_by_role('button', name='이전 질문').click()
    expect(page.get_by_role('button', name='붉어짐', exact=True)).to_have_attribute('aria-pressed', 'true')
    expect(page.get_by_label('가장 중요한 고민')).to_have_value('모공')


def test_home_resume_preserves_unfinished_edit_and_changed_conditions(page, browser_url):
    survey(page, browser_url)
    page.get_by_role('button', name='가이드 생성하기').click()
    expect(page.get_by_role('heading', name='나에게 맞는 메이크업')).to_be_visible(timeout=15000)
    page.get_by_role('button', name='문진·제외 성분 수정').click()
    page.get_by_role('button', name='목적 수정', exact=True).click()
    page.get_by_role('button', name='ON.Derma', exact=True).click()
    page.get_by_role('button', name='진행하던 상담 이어가기').click()
    expect(page.get_by_role('heading', name='어떤 상황에서 메이크업을 하나요?')).to_be_visible()
    page.get_by_role('button', name='비즈니스/공식행사').click()
    page.get_by_role('button', name='ON.Derma', exact=True).click()
    page.get_by_role('button', name='진행하던 상담 이어가기').click()
    expect(page.get_by_role('heading', name='이 조건으로 가이드를 만들까요?')).to_be_visible()
    expect(page.get_by_text('비즈니스/공식행사', exact=True)).to_be_visible()


def test_simplified_result_images_comparison_and_mobile(page, browser_url):
    survey(page, browser_url)
    page.get_by_role('button', name='가이드 생성하기').click()
    tab = page.get_by_role('tab', name='메이크업', exact=True)
    expect(tab).to_be_visible(timeout=15000)
    expect(tab).to_be_focused()
    expect(page.get_by_role('heading', name='나의 조건으로 만든 가이드')).to_have_count(0)
    expect(page.get_by_text('내 조건·요약 보기', exact=True)).to_have_count(0)
    expect(page.get_by_role('heading', name='더 궁금한 점이 있나요?')).to_have_count(0)
    expect(page.get_by_role('button', name='첫 번째 단계를 더 자세히 설명해줘')).to_have_count(0)
    expect(page.get_by_role('button', name='사용하는 도구의 사용법을 알려줘')).to_have_count(0)
    page.locator('#guide-makeup summary').first.click()
    expect(page.get_by_role('button', name='이 단계 질문하기')).to_have_count(0)
    expect(page.get_by_role('button', name=re.compile('추천 근거'))).to_have_count(0)
    expect(page.get_by_role('button', name='참고 자료 보기')).to_have_count(0)
    expect(page.locator('#guide-makeup')).to_contain_text('API 수명주기 시험용 응답')
    page.get_by_role('tab', name='스킨케어').click()
    page.locator('#guide-skincare summary').first.click()
    expect(page.locator('#guide-skincare')).to_contain_text('보습')
    expect(page.locator('#guide-skincare').get_by_role('button', name=re.compile('추천 근거'))).to_have_count(0)
    choose_products(page)
    expect(page.get_by_text('상품 이미지를 준비 중이에요').first).to_be_visible()
    page.get_by_role('tab', name='제품·비교').click()
    for _ in range(2):
        page.get_by_role('button', name='비교·저장에 담기', exact=True).first.click()
    page.set_viewport_size({'width': 390, 'height': 844})
    expect(page.get_by_role('table', name='선택한 제품 비교')).to_be_visible()
    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
    page.get_by_role('button', name='선택 모두 해제').click()
    expect(page.get_by_role('table', name='선택한 제품 비교')).not_to_be_visible()
    expect(page.get_by_role('button', name='✓ 선택됨', exact=True)).to_have_count(0)


def test_followup_error_does_not_regenerate_guide_and_mobile_help_closes(page, browser_url):
    page.set_viewport_size({'width': 390, 'height': 844})
    page.goto(browser_url)
    page.get_by_role('button', name='이용 방법 열기').click()
    expect(page.get_by_role('dialog')).to_be_visible()
    page.keyboard.press('Escape')
    expect(page.get_by_role('dialog')).not_to_be_visible()
    survey(page, browser_url)
    page.get_by_role('button', name='가이드 생성하기').click()
    expect(page.get_by_role('heading', name='나에게 맞는 메이크업')).to_be_visible(timeout=15000)
    key = page.evaluate("localStorage.getItem('on-derma-session')")
    analyses_before = page.request.get(f'{browser_url}/api/sessions/{key}').json()['analyses']
    page.route('**/api/sessions/*/messages', lambda route: route.fulfill(status=503, json={'detail': '시험용 추가 질문 연결 실패'}))
    page.get_by_label('상담 메시지', exact=True).fill('내 질문을 유지해줘')
    page.get_by_role('button', name='메시지 보내기').click()
    expect(page.get_by_role('alert')).to_contain_text('추가 답변을 받지 못했어요')
    page.get_by_role('button', name='질문 다시 입력').click()
    expect(page.get_by_label('상담 메시지', exact=True)).to_have_value('내 질문을 유지해줘')
    expect(page.get_by_role('alert')).not_to_be_visible()
    assert page.request.get(f'{browser_url}/api/sessions/{key}').json()['analyses'] == analyses_before


def test_failed_followup_is_restored_after_reload(page, browser_url, monkeypatch):
    survey(page, browser_url)
    page.get_by_role('button', name='가이드 생성하기').click()
    expect(page.get_by_role('heading', name='나에게 맞는 메이크업')).to_be_visible(timeout=15000)

    def failed_model(*args, **kwargs):
        raise ValueError('Isolated test model failure')
    monkeypatch.setattr(BrowserPipeline, 'generate', failed_model)
    page.get_by_label('상담 메시지', exact=True).fill('실패한 질문을 복구해줘')
    page.get_by_role('button', name='메시지 보내기').click()
    expect(page.get_by_role('button', name='질문 다시 입력')).to_be_visible(timeout=15000)
    page.reload()
    expect(page.get_by_role('button', name='질문 다시 입력')).to_be_visible()
    expect(page.get_by_role('button', name='나의 가이드 다시 보기')).to_be_focused()
    page.get_by_role('button', name='질문 다시 입력').click()
    expect(page.get_by_label('상담 메시지', exact=True)).to_have_value('실패한 질문을 복구해줘')


def test_survey_shows_only_current_question_and_closes_answer_history(page, browser_url):
    page.goto(browser_url)
    page.get_by_role('button', name='내 가이드 만들기').click()
    page.get_by_role('button', name='붉어짐', exact=True).click()
    page.get_by_role('button', name='다음 질문').click()
    page.get_by_role('button', name='내 답변 보기').click()
    expect(page.get_by_role('dialog')).to_be_visible()
    expect(page.get_by_role('dialog')).to_contain_text('붉어짐')
    page.keyboard.press('Escape')
    expect(page.get_by_role('dialog')).not_to_be_visible()
    page.get_by_label('화장할 때 불편한 점', exact=True).fill('화장이 들떠요')
    page.reload()
    expect(page.get_by_label('화장할 때 불편한 점', exact=True)).to_have_value('화장이 들떠요')
    page.get_by_role('button', name='다음 질문').click()
    expect(page.get_by_role('heading', name='평소 피부 타입을 알려주세요.')).to_be_visible()
    expect(page.get_by_role('heading', name='화장할 때 어떤 점이 불편한가요?')).to_have_count(0)
    expect(page.get_by_role('dialog')).not_to_be_visible()
    expect(page.get_by_text('화장이 들떠요', exact=True).last).to_be_visible()
    page.reload()
    expect(page.get_by_role('heading', name='평소 피부 타입을 알려주세요.')).to_be_visible()
    expect(page.get_by_role('dialog')).not_to_be_visible()
    page.get_by_role('button', name='이전 질문').click()
    expect(page.get_by_label('화장할 때 불편한 점', exact=True)).to_have_value('화장이 들떠요')


@pytest.mark.parametrize('kind', ['analysis', 'message'])
@pytest.mark.parametrize('failures', [1, 3])
def test_transient_poll_error_recovers_without_resubmitting(page, browser_url, kind, failures):
    survey(page, browser_url)
    if kind == 'message':
        page.get_by_role('button', name='가이드 생성하기').click()
        expect(page.get_by_role('heading', name='나에게 맞는 메이크업')).to_be_visible(timeout=15000)
    calls = 0
    def transient_error(route):
        nonlocal calls
        calls += 1
        if calls <= failures:
            route.abort()
        else:
            route.continue_()
    page.route('**/api/analyses/*', transient_error)
    if kind == 'message':
        page.get_by_label('상담 메시지', exact=True).fill('퍼프 사용법 알려줘')
        page.get_by_role('button', name='메시지 보내기').click()
    else:
        page.get_by_role('button', name='가이드 생성하기').click()
    if failures == 3:
        page.get_by_role('button', name='결과 조회 다시 연결').click(timeout=15000)
    if kind == 'message':
        expect(page.get_by_text('현재 가이드의 퍼프 사용법을 설명합니다.', exact=True)).to_be_visible(timeout=15000)
    else:
        expect(page.get_by_role('heading', name='나에게 맞는 메이크업')).to_be_visible(timeout=15000)
    expect(page.get_by_role('alert')).not_to_be_visible()
    key = page.evaluate("localStorage.getItem('on-derma-session')")
    jobs = page.request.get(f'{browser_url}/api/sessions/{key}').json()['analyses']
    assert len(jobs) == (2 if kind == 'message' else 1)
    assert calls >= 2


def test_result_tabs_details_and_followup_keep_the_conversation_compact(page, browser_url):
    survey(page, browser_url)
    page.get_by_role('button', name='가이드 생성하기').click()
    expect(page.get_by_role('heading', name='나에게 맞는 메이크업')).to_be_visible(timeout=15000)
    expect(page.get_by_role('heading', name='함께 고려할 스킨케어')).to_have_count(0)
    expect(page.get_by_text('API 수명주기 시험용 응답', exact=True)).not_to_be_visible()
    page.locator('#guide-makeup summary').first.click()
    expect(page.get_by_text('API 수명주기 시험용 응답', exact=True)).to_be_visible()
    page.get_by_role('tab', name='메이크업', exact=True).focus()
    page.keyboard.press('ArrowRight')
    expect(page.get_by_role('tab', name='스킨케어')).to_be_focused()
    expect(page.get_by_role('tab', name='스킨케어')).to_have_attribute('aria-selected', 'true')
    expect(page.get_by_role('heading', name='나에게 맞는 메이크업')).to_have_count(0)
    expect(page.get_by_role('heading', name='함께 고려할 스킨케어')).to_be_visible()
    page.get_by_label('상담 메시지', exact=True).fill('퍼프 사용법 알려줘')
    page.get_by_role('button', name='메시지 보내기').click()
    expect(page.get_by_text('현재 가이드의 퍼프 사용법을 설명합니다.', exact=True)).to_be_visible(timeout=15000)
    expect(page.get_by_role('tablist')).to_have_count(0)
    page.reload()
    expect(page.get_by_role('tablist')).to_have_count(0)
    page.get_by_role('button', name='나의 가이드 다시 보기').click()
    expect(page.get_by_role('heading', name='나에게 맞는 메이크업')).to_be_visible()
    page.get_by_role('tab', name='제품·비교').click()
    with page.expect_download() as event:
        page.get_by_role('button', name='가이드 내려받기').click()
    assert event.value.suggested_filename == 'ON-Derma-guide.md'


def test_guide_precedes_unselected_product_filters_and_price_changes_keep_guide(page, browser_url):
    survey(page, browser_url)
    expect(page.get_by_role('button', name='크림', exact=True)).to_have_count(0)
    expect(page.get_by_label('직접 입력한 예산')).to_have_count(0)
    page.get_by_role('button', name='가이드 생성하기').click()
    expect(page.get_by_role('heading', name='나에게 맞는 메이크업')).to_be_visible(timeout=15000)
    key = page.evaluate("localStorage.getItem('on-derma-session')")
    session = page.request.get(f'{browser_url}/api/sessions/{key}').json()
    original = session['analyses'][-1]['result']
    assert original['profile']['product_category'] is None and not original['products']
    page.get_by_role('button', name='제형·가격 선택하고 제품 찾기').click()
    search = page.get_by_role('button', name='이 조건으로 제품 찾기')
    expect(search).to_be_disabled()
    expect(page.get_by_role('button', name='크림', exact=True)).to_have_attribute('aria-pressed', 'false')
    page.get_by_role('button', name='크림', exact=True).click()
    expect(search).to_be_disabled()
    page.get_by_role('button', name='30,000원 이하').click()
    search.click()
    expect(page.get_by_role('button', name='비교·저장에 담기').first).to_be_visible()
    expect(page.get_by_role('form', name='제품 조건 선택')).not_to_be_visible()
    page.get_by_role('button', name='제품 조건 변경', exact=True).click()
    page.get_by_role('button', name='20,000원 이하').click()
    search.click()
    expect(page.get_by_role('heading', name='이번에는 제품 후보가 없어요.')).to_be_visible()
    page.reload()
    page.get_by_role('tab', name='제품·비교').click()
    page.get_by_role('button', name='제품 조건 변경', exact=True).click()
    expect(page.get_by_role('button', name='20,000원 이하')).to_have_attribute('aria-pressed', 'true')
    after = page.request.get(f'{browser_url}/api/sessions/{key}').json()['analyses'][-1]['result']
    assert after['guide'] == original['guide'] and after['evidence'] == original['evidence']
    for width in (320, 390, 768, 1440):
        page.set_viewport_size({'width': width, 'height': 900})
        assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')


def test_multiple_tools_toggle_persist_and_reach_analysis(page, browser_url):
    survey(page, browser_url)
    page.get_by_role('button', name='도구 수정', exact=True).click()
    page.get_by_role('button', name='퍼프', exact=True).click()
    expect(page.get_by_role('button', name='수정 완료')).to_be_disabled()
    for tool in ['브러시', '손']:
        page.get_by_role('button', name=tool, exact=True).click()
    page.reload()
    for tool in ['브러시', '손']:
        expect(page.get_by_role('button', name=tool, exact=True)).to_have_attribute('aria-pressed', 'true')
    expect(page.get_by_role('button', name='퍼프', exact=True)).to_have_attribute('aria-pressed', 'false')
    page.get_by_role('button', name='수정 완료').click()
    page.get_by_role('button', name='가이드 생성하기').click()
    expect(page.get_by_role('heading', name='나에게 맞는 메이크업')).to_be_visible(timeout=15000)
    key = page.evaluate("localStorage.getItem('on-derma-session')")
    session = page.request.get(f'{browser_url}/api/sessions/{key}').json()
    assert session['profile']['tools'] == ['브러시', '손']


def test_recent_history_keeps_two_guides_after_new_survey_and_reload(page, browser_url):
    survey(page, browser_url)
    page.get_by_role('button', name='가이드 생성하기').click()
    expect(page.get_by_role('heading', name='나에게 맞는 메이크업')).to_be_visible(timeout=15000)
    first = page.evaluate("localStorage.getItem('on-derma-session')")
    recent = page.get_by_label('최근 상담 목록', exact=True)
    first_button = recent.get_by_role('button', name=re.compile('^붉어짐 ·.*가이드 저장됨$'))
    expect(first_button).to_contain_text('가이드 저장됨')
    page.get_by_role('button', name='새 가이드 만들기').click()
    page.get_by_role('button', name='모공', exact=True).click()
    page.get_by_role('button', name='다음 질문').click()
    page.get_by_label('화장할 때 불편한 점', exact=True).fill('코에 화장이 끼어요')
    page.get_by_role('button', name='다음 질문').click()
    for label in ['복합성', '데일리', '브러시']:
        page.get_by_role('button', name=label, exact=True).click()
    page.get_by_role('button', name='다음 질문').click()
    direct = page.get_by_role('button', name='직접 입력하기')
    previous = page.get_by_role('button', name='이전 질문')
    skip = page.get_by_role('button', name='제외할 성분 없어요')
    assert abs(direct.bounding_box()['y'] - previous.bounding_box()['y']) < 2
    assert direct.bounding_box()['y'] > skip.bounding_box()['y']
    direct.click()
    expect(page.get_by_label('상담 메시지', exact=True)).to_be_focused()
    first_button.click()
    expect(page.get_by_role('heading', name='나에게 맞는 메이크업')).to_be_visible()
    recent.get_by_role('button', name=re.compile('^모공 · 코에 화장이 끼어요 문진')).click()
    expect(page.get_by_role('heading', name='피하고 싶은 성분이 있나요?')).to_be_visible()
    skip.click()
    page.get_by_role('button', name='가이드 생성하기').click()
    expect(page.get_by_role('heading', name='나에게 맞는 메이크업')).to_be_visible(timeout=15000)
    second = page.evaluate("localStorage.getItem('on-derma-session')")
    assert first != second
    expect(recent.get_by_role('button', name=re.compile('가이드 저장됨$'))).to_have_count(2)
    page.reload()
    expect(recent.get_by_role('button', name=re.compile('가이드 저장됨$'))).to_have_count(2)
    first_button.click()
    expect(page.get_by_role('heading', name='나에게 맞는 메이크업')).to_be_visible()
    expect(first_button).to_have_attribute('aria-current', 'true')
    assert page.evaluate("localStorage.getItem('on-derma-session')") == first
    recent.get_by_role('button', name=re.compile('^모공 ·.*가이드 저장됨$')).click()
    expect(page.get_by_role('heading', name='나에게 맞는 메이크업')).to_be_visible()
    assert page.evaluate("localStorage.getItem('on-derma-session')") == second

    page.once('dialog', lambda dialog: dialog.dismiss())
    recent.get_by_role('button', name=re.compile('^붉어짐 ·.*상담 삭제$')).click()
    expect(first_button).to_be_visible()
    page.once('dialog', lambda dialog: dialog.accept())
    recent.get_by_role('button', name=re.compile('^붉어짐 ·.*상담 삭제$')).click()
    expect(first_button).to_have_count(0)
    expect(page.get_by_role('heading', name='나에게 맞는 메이크업')).to_be_visible()
    page.reload()
    expect(first_button).to_have_count(0)
    assert page.request.get(f'{browser_url}/api/sessions/{first}').status == 404
    page.once('dialog', lambda dialog: dialog.accept())
    recent.get_by_role('button', name=re.compile('^모공 ·.*상담 삭제$')).click()
    expect(page.get_by_role('heading', name=re.compile('오늘의 피부 고민,.*같이 풀어볼까요'))).to_be_visible()
    expect(recent.get_by_role('button', name=re.compile('상담 삭제$'))).to_have_count(0)
    assert page.evaluate("localStorage.getItem('on-derma-session')") is None


def test_all_product_categories_can_be_selected_and_restored(page, browser_url):
    survey(page, browser_url)
    page.get_by_role('button', name='가이드 생성하기').click()
    expect(page.get_by_role('heading', name='나에게 맞는 메이크업')).to_be_visible(timeout=15000)
    page.get_by_role('tab', name='제품·비교').click()
    page.get_by_role('button', name='제한 없음', exact=True).click()
    categories = [('cream', '크림'), ('serum', '세럼·앰플'), ('toner', '토너'), ('lotion', '로션'), ('mist_oil', '미스트·오일'), ('set', '스킨케어 세트')]
    for key, label in categories:
        if not page.get_by_role('button', name=label, exact=True).is_visible():
            page.get_by_role('button', name='제품 조건 변경', exact=True).click()
        page.get_by_role('button', name=label, exact=True).click()
        with page.expect_response(lambda response: response.url.endswith('/products') and response.request.method == 'POST') as response:
            page.get_by_role('button', name='이 조건으로 제품 찾기', exact=True).click()
        result = response.value.json()['result']
        assert result['profile']['product_category'] == key
        assert result['products'] and all(p['category'] == key for p in result['products'])
        expect(page.get_by_role('region', name='성분별 제품 연결')).to_contain_text('판테놀')
        expect(page.get_by_role('form', name='제품 조건 선택')).not_to_be_visible()
        page.get_by_role('button', name='제품 조건 변경', exact=True).click()
        expect(page.get_by_role('button', name=label, exact=True)).to_have_attribute('aria-pressed', 'true')
    assert len(result['products'][0]['matched_components']) == 2
    expect(page.get_by_text('추천 성분 1/1 포함', exact=True)).to_be_visible()
    page.reload()
    page.get_by_role('tab', name='제품·비교').click()
    page.get_by_role('button', name='제품 조건 변경', exact=True).click()
    expect(page.get_by_role('button', name='스킨케어 세트', exact=True)).to_have_attribute('aria-pressed', 'true')
    page.get_by_text('추천 이유·전성분 확인', exact=True).first.click()
    expect(page.get_by_text('추천 성분 1/1 포함', exact=True)).to_be_visible()
