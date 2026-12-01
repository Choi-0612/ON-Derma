from collections import Counter

from scripts.prepare_makeup_fragments import build_example, fragments, selected_method


class Tokenizer:
    def apply_chat_template(self, messages, **kwargs):
        return list(range(sum(len(message['content']) for message in messages) // 3))


def test_partial_answer_keeps_actions_around_unsupported_claims():
    rejected = Counter()
    answer = '레이저 치료가 필요합니다. 파운데이션은 퍼프로 소량 두드려 바릅니다. 은행잎추출물 성분은 피부를 개선합니다. 파우더를 얇게 눌러 마무리합니다.'
    parts = fragments(answer, rejected)
    assert parts == ['파운데이션은 퍼프로 소량 두드려 바릅니다.', '파우더를 얇게 눌러 마무리합니다.']
    assert all(part in answer for part in parts)
    assert rejected['unsupported_passage'] == 2
    assert fragments('컨실러를 퍼프로 얇게 두드려 바릅니다, 또한 성분 효과는 탁월합니다.', Counter()) == ['컨실러를 퍼프로 얇게 두드려 바릅니다']


def test_only_explicit_tool_alternatives_are_removed():
    assert selected_method('손끝이나 퍼프로 소량 두드려 바릅니다.', ['퍼프']) == '퍼프로 소량 두드려 바릅니다.'
    assert selected_method('브러시로 펴고 퍼프로 눌러줍니다.', ['퍼프']) is None
    assert selected_method('스펀지로 얇게 두드려 바릅니다.', ['퍼프'])


def test_salvaged_target_has_real_reference_and_no_invented_ingredients():
    row = {'record_id': 'makeup:partial', 'question': '퍼프로 화장합니다. 들뜸 없이 커버하는 방법은 무엇인가요?', 'concern': '색소침착', 'skin_type': '정상'}
    row['answer'] = '피부 개선에는 성분 관리가 필요합니다. 컨실러를 손끝이나 퍼프로 소량 두드려 바릅니다. 브러시로 파우더를 얇게 쓸어줍니다.'
    example = build_example(row, fragments(row['answer'], Counter()), Tokenizer(), 1024, Counter())
    assert len(example['guide']['makeup_steps']) == 1
    assert example['profile']['tools'] == ['퍼프']
    assert example['guide']['makeup_steps'][0]['method'] == '컨실러를 퍼프로 소량 두드려 바릅니다.'
    assert example['guide']['ingredient_candidates'] == []
    assert all(part in row['answer'] for part in example['reference_excerpts'])
    assert 'not_expert_review' in example['review_kind']
    assert build_example(row, fragments(row['answer'], Counter()), Tokenizer(), 5, Counter()) is None
