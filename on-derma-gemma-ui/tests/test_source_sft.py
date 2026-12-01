from ai.guide_contract import ingredient_roles, skincare_parts
from ai.ingredients import canonical, present_in_text
from scripts.prepare_source_sft import source_reason


def test_alternative_ingredients_do_not_exchange_mechanisms():
    text = '멜라닌 이동을 억제하는 나이아신아마이드나 피부 턴오버를 돕는 레티놀 성분을 활용하는 것이 효과적입니다.'
    assert present_in_text('나이아신아마이드', text)
    assert ingredient_roles({'answer': text}) == []
    assert not present_in_text('레티놀', '레티놀이소스테아레이트')
    assert ingredient_roles({'answer': '나이아신아마이드와 레티노이드 성분은 피지 조절과 피부 탄력 개선에 도움을 줄 수 있습니다.'}) == []
    assert canonical('레티노이드') != canonical('레티놀')


def test_bad_claim_does_not_discard_a_separate_useful_sentence():
    text = '판테놀은 보습에 도움을 줍니다. 판테놀로 혈관을 안정시키는 것이 좋습니다.'
    parts = skincare_parts({'answer': text})
    assert parts['ingredients'] == [{'name': '판테놀', 'passage': '판테놀은 보습에 도움을 줍니다.', 'roles': ['보습']}]
    assert parts['passages'] == ['판테놀은 보습에 도움을 줍니다.']


def test_roles_of_other_products_are_not_ingredient_roles():
    for text in [
        '저녁 세안 후, 살리실산 제품을 주 2-3회 사용하고, 모공을 막지 않는 논코메도제닉 보습제로 마무리하는 것을 추천합니다.',
        '나이아신아마이드 세럼과 가벼운 보습제는 매일 사용해주세요.',
        '레티놀은 주 2-3회 저녁에 소량으로 시작하여 피부 적응을 돕고, 낮에는 반드시 자외선 차단제를 사용해 피부를 보호하는 것이 중요합니다.',
        '레티놀 사용 중에는 피부 보호를 위해 매일 자외선 차단제를 반드시 사용해야 합니다.',
        '레티놀 제품과 충분한 보습 크림을 사용하는 것이 좋습니다.',
        '보습 단계에서 나이아신아마이드 세럼을 꾸준히 사용해 보세요.',
        '나이아신아마이드나 트라넥삼산 성분이 함유된 미백 제품을 꾸준히 사용하세요.',
    ]:
        assert ingredient_roles({'answer': text}) == []


def test_rationale_keeps_source_words_and_does_not_complete_clipped_text():
    task = {'name': '나이아신아마이드', 'concern': '여드름', 'roles': ['피지 조절', '장벽 강화'],
            'passages': ['나이아신아마이드 세럼으로 피지를 조절하며 피부 장벽을 강화해주세요.']}
    reason = source_reason(task)
    assert task['passages'][0] in reason and '여드름' in reason
    assert '염증' not in reason and '콜라겐' not in reason
    task['passages'] = ['나이아신아마이드 성분으로 피지를 조절하고']
    assert source_reason(task).startswith('나이아신아마이드 성분으로 피지를 조절합니다.')
    task['passages'] = ['미백에 도움을 주는 나이아신아마이드']
    assert source_reason(task) is None


def test_other_concern_component_is_omitted_without_inventing_a_connection():
    task = {'name': '레티놀', 'concern': '색소침착', 'roles': ['탄력 개선'],
            'passages': ['레티놀은 모공 주변의 탄력을 개선하는 데 도움을 줄 수 있습니다.']}
    assert source_reason(task) is None


def test_unmapped_coingredient_does_not_supply_an_individual_role():
    joint = '붉어진 피부를 진정시키고 장벽을 강화하기 위해 나이아신아마이드(Niacinamide)와 아줄렌(Azulene) 성분을 추천합니다.'
    assert ingredient_roles({'answer': joint}) == []
    separate = '나이아신아마이드는 피부 장벽 강화에 도움을 줍니다.'
    assert ingredient_roles({'answer': joint + ' ' + separate}) == [
        {'name': '나이아신아마이드', 'passage': separate, 'roles': ['장벽 강화']}]


def test_like_ingredient_is_not_a_coingredient_list():
    text = '판테놀과 같은 성분은 보습에 도움을 줍니다.'
    assert ingredient_roles({'answer': text}) == [{'name': '판테놀', 'passage': text, 'roles': ['보습']}]


def test_other_skin_type_component_is_omitted_but_role_can_be_salvaged():
    task = {'name': '나이아신아마이드', 'concern': '색소침착', 'skin_type': '건성',
            'roles': ['미백', '피지 조절'],
            'passages': ['나이아신아마이드는 멜라닌 이동을 억제하고 피지 조절 기능도 있어 복합성 피부에 특히 적합합니다.']}
    assert source_reason(task) is None
    task['passages'].append('나이아신아마이드는 멜라닌 이동을 억제합니다.')
    assert '멜라닌 이동' in source_reason(task) and '복합성' not in source_reason(task)
    task['passages'] = task['passages'][:1]
    task['skin_type'] = '복합성'
    assert '복합성' in source_reason(task)
