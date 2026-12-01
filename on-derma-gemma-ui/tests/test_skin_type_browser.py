from playwright.sync_api import expect

from tests.test_browser import browser_url
from tests.test_skin_type import submission
from backend.skin_type import LEGACY_VERSION, VERSION


def complete(page, option=0):
    page.get_by_role('button', name='16문항 시작하기').click()
    dialog = page.get_by_role('dialog')
    for index in range(16):
        options = dialog.get_by_role('group').get_by_role('button')
        options.nth(option).click()
        dialog.get_by_role('button', name='결과 확인하기' if index == 15 else '다음 →', exact=True).click()
    return dialog


def test_home_test_applies_and_restores_result_through_consultation(page, browser_url):
    errors = []
    page.on('pageerror', lambda error: errors.append(str(error)))
    page.goto(browser_url)
    page.get_by_role('button', name='피부유형부터 알아보기').click()
    dialog = complete(page)
    expect(dialog.get_by_text('DRNT', exact=True)).to_be_visible()
    expect(dialog.get_by_role('heading', name='보송포근 가나디', exact=True)).to_be_visible()
    image = dialog.get_by_role('img', name='보송포근 가나디 캐릭터', exact=True)
    expect(image).to_be_visible()
    expect(image).to_have_js_property('complete', True)
    assert image.evaluate('(image) => image.complete && image.naturalWidth > 0')
    expect(dialog.locator('a[href*="SKN23-4th-3TEAM"]')).to_have_count(0)
    expect(dialog.get_by_text('On You', exact=False)).to_have_count(0)
    expect(dialog.get_by_text('보습 소품과 은은한 윤기·볼빛·작은 점·잔주름으로 피부 경향을 표현했어요.', exact=True)).to_be_visible()
    expect(dialog.get_by_text('원검사와 별도로 검증하지 않았어요.', exact=False)).to_be_visible()
    dialog.get_by_role('button', name='이 결과로 문진 계속하기').click()
    expect(page.get_by_role('heading', name='어떤 피부 고민이 있나요?')).to_be_visible()
    page.get_by_role('button', name='붉어짐', exact=True).click()
    page.get_by_role('button', name='다음 질문').click()
    page.get_by_label('화장할 때 불편한 점', exact=True).fill('볼에 화장이 들떠요')
    page.get_by_role('button', name='다음 질문').click()
    page.get_by_role('button', name='반영한 설문 결과로 계속하기').click()
    page.get_by_role('button', name='데일리', exact=True).click()
    page.get_by_role('button', name='퍼프', exact=True).click()
    page.get_by_role('button', name='다음 질문').click()
    page.get_by_role('button', name='제외할 성분 없어요', exact=True).click()
    expect(page.get_by_text('건성 · 16유형 설문 반영', exact=True)).to_be_visible()
    page.reload()
    page.get_by_role('button', name='16유형 결과 다시 보기').click()
    expect(page.get_by_role('heading', name='보송포근 가나디', exact=True)).to_be_visible()
    page.get_by_role('button', name='피부유형 테스트 닫기').click()
    # Complete the real API persistence path; the generation model is an isolated test double.
    page.get_by_role('button', name='가이드 생성하기').click()
    expect(page.get_by_role('heading', name='나에게 맞는 메이크업')).to_be_visible(timeout=15000)
    expect(page.get_by_label('최근 상담 목록', exact=True)).to_contain_text('가이드 저장됨')
    page.reload()
    page.get_by_role('button', name='바우만 피부유형 테스트', exact=False).click()
    expect(page.get_by_role('heading', name='보송포근 가나디', exact=True)).to_be_visible()
    assert not errors


def test_mobile_unknowns_previous_answer_and_no_overflow(page, browser_url):
    page.set_viewport_size({'width': 390, 'height': 844})
    page.goto(browser_url)
    page.get_by_role('button', name='피부유형부터 알아보기').click()
    page.get_by_role('button', name='16문항 시작하기').click()
    dialog = page.get_by_role('dialog')
    expect(dialog.get_by_role('button', name='다음 →', exact=True)).to_be_disabled()
    dialog.get_by_role('group').get_by_role('button', name='잘 모르겠어요', exact=False).click()
    dialog.get_by_role('button', name='다음 →', exact=True).click()
    dialog.get_by_role('button', name='← 이전', exact=True).click()
    expect(dialog.get_by_role('group').get_by_role('button', name='잘 모르겠어요', exact=False)).to_have_attribute('aria-pressed', 'true')
    for index in range(16):
        dialog.get_by_role('group').get_by_role('button', name='잘 모르겠어요', exact=False).click()
        dialog.get_by_role('button', name='결과 확인하기' if index == 15 else '다음 →', exact=True).click()
    expect(dialog.get_by_role('heading', name='유형 판정 보류', exact=True)).to_be_visible()
    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
    assert dialog.evaluate('(element) => element.scrollWidth <= element.clientWidth')
    dialog.get_by_role('button', name='보류한 축을 유지하고 계속하기').click()
    expect(page.get_by_role('heading', name='어떤 피부 고민이 있나요?')).to_be_visible()


def test_test_can_retry_api_failure_and_close_without_applying(page, browser_url):
    page.goto(browser_url)
    page.route('**/api/skin-type/questions', lambda route: route.fulfill(status=503, json={'detail': '일시적인 연결 오류'}))
    page.get_by_role('button', name='피부유형부터 알아보기').click()
    expect(page.get_by_role('alert')).to_contain_text('일시적인 연결 오류')
    page.unroute('**/api/skin-type/questions')
    page.get_by_role('button', name='다시 불러오기').click()
    page.get_by_role('button', name='16문항 시작하기').click()
    page.keyboard.press('Escape')
    expect(page.get_by_role('dialog')).not_to_be_visible()
    expect(page.get_by_role('button', name='내 가이드 만들기')).to_be_visible()


def test_legacy_result_requires_fresh_answers_for_new_source_items(page, browser_url, profile):
    key = page.request.post(f'{browser_url}/api/sessions').json()['id']
    payload = profile.model_dump() | {'skin_type_assessment': submission(1) | {'version': LEGACY_VERSION}}
    assert page.request.patch(f'{browser_url}/api/sessions/{key}/profile', data=payload).ok
    page.add_init_script(f"localStorage.setItem('on-derma-session', '{key}')")
    page.goto(browser_url)
    page.get_by_role('button', name='16유형 결과 다시 보기').click()
    dialog = page.get_by_role('dialog')
    expect(dialog.get_by_text('이전 버전의 자체 설문 결과예요.', exact=False)).to_be_visible()
    expect(dialog.get_by_text('DRNT', exact=True)).to_be_visible()
    dialog.get_by_role('button', name='새 문항으로 다시 검사', exact=True).click()
    expect(dialog.get_by_role('button', name='다음 →', exact=True)).to_be_disabled()
    expect(dialog.get_by_role('link', name='바우만 원문 1부 · 4번 문항')).to_be_visible()
    for index in range(16):
        dialog.get_by_role('group').get_by_role('button').nth(3).click()
        dialog.get_by_role('button', name='결과 확인하기' if index == 15 else '다음 →', exact=True).click()
    expect(dialog.get_by_role('heading', name='조심조심 라쿤', exact=True)).to_be_visible()
    generated = dialog.get_by_role('img', name='조심조심 라쿤 캐릭터', exact=True)
    expect(generated).to_have_js_property('complete', True)
    assert generated.evaluate('(image) => image.naturalWidth > 0')
    dialog.get_by_role('button', name='이 결과로 문진 계속하기').click()
    page.get_by_role('button', name='가이드 생성하기').click()
    expect(page.get_by_role('heading', name='나에게 맞는 메이크업')).to_be_visible(timeout=15000)
    saved = page.request.get(f'{browser_url}/api/sessions/{key}').json()['profile']
    assert saved['skin_type_assessment']['version'] == VERSION
    assert set(saved['skin_type_assessment']['answers'].values()) == {4}


def test_lifestyle_wrinkle_questions_and_passive_smoking_are_answerable(page, browser_url):
    page.goto(browser_url)
    page.get_by_role('button', name='피부유형부터 알아보기').click()
    page.get_by_role('button', name='16문항 시작하기').click()
    dialog = page.get_by_role('dialog')
    for index in range(16):
        if index >= 12:
            assert '주름' not in dialog.get_by_role('heading').inner_text()
        if index == 14:
            dialog.get_by_role('button', name='가족·동료 등의 연기에 자주 노출됐어요', exact=False).click()
        else:
            dialog.get_by_role('group').get_by_role('button').nth(0).click()
        dialog.get_by_role('button', name='결과 확인하기' if index == 15 else '다음 →', exact=True).click()
    expect(dialog.get_by_role('heading', name='보송포근 가나디', exact=True)).to_be_visible()
    expect(dialog.get_by_text('DRNT', exact=True)).to_be_visible()
