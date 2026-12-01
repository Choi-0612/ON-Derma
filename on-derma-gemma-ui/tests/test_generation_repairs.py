import copy
import json

import pytest

from ai.generate import generate_guide, validate_guide
from ai.guide_contract import build_prompt
from ai.retrieval import rank_makeup
from ai.source_parts import method_title
from backend.schemas import Guide
from tests.test_generate import refs


@pytest.mark.parametrize('title,method,expected', [
    ('파운데이션 사용', '컨실러를 퍼프로 소량 두드려 얇게 발라주세요.', '컨실러 사용'),
    ('블러셔 사용', '미세 파우더를 퍼프로 소량 눌러 마무리해주세요.', '파우더 사용'),
    ('그라운드 사용', '베이스를 퍼프로 소량 두드려 얇게 발라주세요.', '베이스 사용'),
])
def test_display_title_is_derived_without_changing_model_instruction(profile, guide_data, title, method, expected):
    references = refs()
    references['makeup'][0]['answer'] = method
    data = copy.deepcopy(guide_data)
    data['makeup_steps'][0].update(title=title, method=method)

    class Model:
        calls = 0
        def generate(self, messages, **kwargs):
            self.calls += 1
            return json.dumps(data)

    model = Model()
    guide = generate_guide(model, profile, references)
    assert model.calls == 1
    assert guide.makeup_steps[0].title == expected
    assert guide.makeup_steps[0].method == method


def test_title_does_not_call_foundation_free_makeup_foundation():
    assert method_title('파운데이션 프리 메이크업은 파우더를 얇게 눌러주세요.') == '파우더 사용'
    assert method_title('파운데이션 사용 전에 프라이머를 얇게 발라주세요.') == '프라이머 사용'


def test_tool_passage_survives_ranking_and_prompt_limit(profile):
    records = [dict(refs()['makeup'][0], record_id=f'makeup:{i}', answer=answer)
               for i, answer in enumerate([
                   '컨실러를 소량 얇게 발라 경계를 정리합니다.',
                   '파운데이션을 소량 얇게 발라 경계를 정리합니다.',
                   '컨실러를 퍼프로 소량 두드려 발라주세요.',
               ])]
    assert 'makeup:2' in {row['record_id'] for row in rank_makeup(records, profile)[:2]}
    prompt = build_prompt(profile, {'makeup': records, 'skincare': []})
    assert 'makeup:2' in {row['record_id'] for row in prompt.refs['makeup']}


def test_one_word_ingredient_role_is_not_an_explanation(profile, guide_data):
    profile.concerns = [profile.primary_concern] = ['색소침착']
    data = copy.deepcopy(guide_data)
    data['ingredient_candidates'][0]['reason'] = '미백'
    with pytest.raises(ValueError, match='성분 추천 이유'):
        validate_guide(Guide.model_validate(data), refs(), profile)


def test_tool_repair_relabels_replaced_method(profile, guide_data):
    references = refs()
    passage = '컨실러를 퍼프로 소량 두드려 발라주세요.'
    references['makeup'][0]['answer'] = passage
    data = copy.deepcopy(guide_data)
    data['makeup_steps'][0].update(title='파우더 사용', method='파우더를 소량 얇게 발라주세요.')

    class Model:
        def generate(self, messages, **kwargs):
            return json.dumps(data)

    guide = generate_guide(Model(), profile, references)
    assert any(step.method == passage and step.title == '컨실러 사용' for step in guide.makeup_steps)


def test_missing_vector_tool_evidence_is_supplemented_without_using_heldout_or_other_concerns(tmp_path, profile):
    from types import SimpleNamespace
    from ai.retrieval import Retriever
    from backend.db import Knowledge, make_database

    factory = make_database(tmp_path / 'knowledge.sqlite')
    records = [
        ('vector', '붉어짐', 'knowledge', 'usable', '컨실러를 소량 얇게 발라 경계를 정리합니다.'),
        ('anchor', '붉어짐', 'knowledge', 'usable', '컨실러를 퍼프로 소량 두드려 얇게 발라주세요.'),
        ('other', '모공', 'knowledge', 'usable', '컨실러를 퍼프로 소량 두드려 얇게 발라주세요.'),
        ('heldout', '붉어짐', 'evaluation', 'usable', '컨실러를 퍼프로 소량 두드려 얇게 발라주세요.'),
        ('unreviewed', '붉어짐', 'knowledge', 'needs_review', '컨실러를 퍼프로 소량 두드려 얇게 발라주세요.'),
        ('wrong-product', '붉어짐', 'knowledge', 'usable', '마스카라를 퍼프로 소량 두드려 얇게 발라주세요.'),
    ]
    with factory.begin() as db:
        for key, concern, split, quality, answer in records:
            db.add(Knowledge(id=key, body={'record_id': key, 'dataset': 'makeup', 'concern': concern,
                                         'answer': answer, 'question': '', 'split': split, 'quality_status': quality}))
    collection = SimpleNamespace(count=lambda: 1, query=lambda **kwargs: {'metadatas': [[{'record_id': 'vector'}]]})
    retriever = Retriever.__new__(Retriever)
    retriever.factory, retriever.collections = factory, {'makeup': collection}
    retriever.embedder = SimpleNamespace(tokenizer=SimpleNamespace(encode=lambda *a, **k: [1], decode=lambda ids: 'query'),
                                         encode=lambda *a, **k: SimpleNamespace(tolist=lambda: [1., 0.]))
    assert {row['record_id'] for row in retriever.search(profile)['makeup'][:2]} == {'anchor', 'vector'}


def test_tool_anchor_does_not_displace_the_relevant_application(profile):
    profile.makeup_discomfort = '금방 번들거려요'
    rows = [dict(refs()['makeup'][0], record_id=key, answer=answer) for key, answer in [
        ('focus', '미세 파우더를 소량 눌러 번들거림을 정리합니다.'),
        ('irrelevant-tool', '립스틱을 퍼프로 소량 두드려 얇게 발라주세요.'),
        ('other', '블러셔를 소량 얇게 발라 경계를 정리합니다.'),
    ]]
    ranked = rank_makeup(rows, profile)
    assert [row['record_id'] for row in ranked] == ['focus']
    prompt = build_prompt(profile, {'makeup': ranked, 'skincare': []})
    assert [row['record_id'] for row in prompt.refs['makeup']] == ['focus']


def test_citation_retry_keeps_previous_answer_and_allowed_ingredients(profile, guide_data):
    references = refs()
    first = '베이스를 퍼프로 소량 두드려 얇게 바릅니다.'
    second = '컨실러를 퍼프로 국소 부위에 소량 두드려 발라주세요.'
    references['makeup'][0]['answer'] = first
    references['makeup'].append(dict(references['makeup'][0], record_id='makeup:second', answer=second))
    output = copy.deepcopy(guide_data)
    output['makeup_steps'][0].update(method=second, evidence_ids=['M1'])

    class Model:
        calls = 0
        def generate(self, messages, **kwargs):
            self.calls += 1
            if self.calls == 2:
                assert json.loads(messages[-2]['content']) == output
                assert messages[-2]['role'] == 'assistant'
                assert "['판테놀']" in messages[-1]['content']
                assert '오류가 난 부분만 수정' in messages[-1]['content']
                hint = json.loads(messages[-1]['content'].split('아래 실제 출처로 수정하세요: ')[1])
                assert hint == [{'step_index': 0, 'method': second, 'evidence_ids': ['M2']}]
                output['makeup_steps'][0]['evidence_ids'] = ['M2']
            return json.dumps(output, ensure_ascii=False)

    model = Model()
    result = generate_guide(model, profile, references)
    assert model.calls == 2
    assert result.makeup_steps[0].evidence_ids == ['makeup:second']
    assert result.ingredient_candidates[0].name == '판테놀'


def test_complete_json_with_redundant_closing_brace_preserves_answer_and_records_repair(profile, guide_data):
    class Model:
        last_metrics = {}
        def generate(self, messages, **kwargs):
            return json.dumps(guide_data, ensure_ascii=False) + '}'
    model = Model()
    guide = generate_guide(model, profile, refs())
    assert guide.makeup_steps[0].method == guide_data['makeup_steps'][0]['method']
    assert model.last_metrics['guide_repairs']['json_trailing_braces'] == 1


@pytest.mark.parametrize('suffix', ['{}', '\n다른 설명', ']', ',"추가":"답변"'])
def test_json_cleanup_does_not_discard_extra_answers_or_unmatched_arrays(suffix):
    from ai.generate import parse_json
    with pytest.raises(ValueError):
        parse_json('{"a":"문자열의 } 괄호는 데이터"}' + suffix)


def test_relevance_selection_keeps_source_step_order_for_prompt_and_training(profile):
    from scripts.prepare_linked_sft import target_for
    references = refs()
    first = '파운데이션을 퍼프로 소량 두드려 얇게 바릅니다.'
    last = '마지막으로 파우더를 퍼프로 소량 눌러 유분을 정리합니다.'
    references['makeup'][0]['answer'] = first + ' ' + last
    profile.makeup_discomfort = '금방 번들거려요'
    prompt = build_prompt(profile, references)
    assert prompt.refs['makeup'][0]['answer'] == first + '\n' + last
    target = target_for(profile, prompt, references['makeup'][0]['record_id'])
    assert '파운데이션' in target['makeup_steps'][0]['method']
    assert '파우더' in target['makeup_steps'][1]['method']


@pytest.mark.parametrize('text,bad', [
    ('모공 확장에 도움이 됩니다.', True),
    ('모공 확장을 돕습니다.', True),
    ('모공 확장 개선에 도움이 됩니다.', False),
    ('모공 확장을 예방하는 데 도움을 줍니다.', False),
])
def test_pore_expansion_benefit_is_not_confused_with_improvement(text, bad):
    from ai.generate import unsupported_roles
    assert bool(unsupported_roles(text, [text])) == bad


def test_sebum_control_does_not_establish_pore_contraction():
    from ai.generate import unsupported_roles
    claim = '모공의 수렴 및 유지에 도움을 줍니다.'
    assert '모공 축소' in unsupported_roles(claim, ['나이아신아마이드는 피지를 조절하고 장벽을 강화합니다.'])
    assert '모공 축소' not in unsupported_roles(claim, [claim])


def test_prompt_example_names_applied_product_instead_of_only_pressing(profile):
    references = refs()
    references['makeup'][0]['answer'] = '퍼프로 가볍게 눌러주세요. 컨실러를 퍼프로 국소 부위에 소량 두드려 발라주세요.'
    prompt = build_prompt(profile, references)
    example = json.loads(prompt.messages[1]['content'].split('\n', 1)[1])['output_example']
    assert '컨실러' in example['makeup_steps'][0]['method']


def test_retrieved_persons_request_is_not_supplied_as_an_answer(profile):
    references = refs()
    references['makeup'][0]['question'] = '모공을 넓히는 성분 없이 베이스 메이크업을 추천받고 싶습니다.'
    prompt = build_prompt(profile, references)
    assert '추천받고 싶습니다' not in prompt.messages[1]['content']
    assert references['makeup'][0]['answer'] in prompt.messages[1]['content']


def test_powder_blusher_does_not_replace_finishing_powder_after_empty_vector_hits(tmp_path, profile):
    from types import SimpleNamespace
    from ai.retrieval import Retriever
    from backend.db import Knowledge, make_database

    profile.concerns = [profile.primary_concern] = ['모공']
    profile.makeup_discomfort = '금방 번들거려요'
    factory = make_database(tmp_path / 'knowledge.sqlite')
    records = [
        ('blusher', '모공', 'knowledge', 'usable', '파우더 블러셔를 퍼프로 얇게 두드려 발라주세요.'),
        ('finish', '모공', 'knowledge', 'usable', '마무리 파우더를 퍼프로 유분 부위에 소량 눌러주세요.'),
        ('heldout', '모공', 'evaluation', 'usable', '파우더를 퍼프로 소량 눌러주세요.'),
        ('other', '붉어짐', 'knowledge', 'usable', '파우더를 퍼프로 소량 눌러주세요.'),
        ('unreviewed', '모공', 'knowledge', 'needs_review', '파우더를 퍼프로 소량 눌러주세요.'),
    ]
    with factory.begin() as db:
        for key, concern, split, quality, answer in records:
            db.add(Knowledge(id=key, body={'record_id': key, 'dataset': 'makeup', 'concern': concern,
                                         'answer': answer, 'question': '', 'split': split, 'quality_status': quality}))
    collection = SimpleNamespace(count=lambda: 1, query=lambda **kwargs: {'metadatas': [[{'record_id': 'blusher'}]]})
    retriever = Retriever.__new__(Retriever)
    retriever.factory, retriever.collections = factory, {'makeup': collection}
    retriever.embedder = SimpleNamespace(tokenizer=SimpleNamespace(encode=lambda *a, **k: [1], decode=lambda ids: 'query'),
                                         encode=lambda *a, **k: SimpleNamespace(tolist=lambda: [1., 0.]))
    found = retriever.search(profile)
    assert [row['record_id'] for row in found['makeup']] == ['finish']
    assert '블러셔' not in build_prompt(profile, dict(found, skincare=[])).messages[1]['content']
    profile.makeup_discomfort = '파우더 블러셔 사용법을 알려주세요'
    assert [row['record_id'] for row in retriever.search(profile)['makeup']] == ['blusher']
