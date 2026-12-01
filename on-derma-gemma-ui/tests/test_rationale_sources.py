import json

from ai.guide_contract import build_prompt, ingredient_roles
from ai.ingredients import canonical
from scripts.prepare_linked_sft import source_profile
from tests.test_linked_sft import makeup


def test_generic_ceramide_does_not_give_niacinamide_its_barrier_role():
    row = {'answer': '나이아신아마이드 성분으로 미백 관리를 하고 세라마이드 크림으로 피부 장벽을 강화하며 보습을 더합니다.'}
    items = ingredient_roles(row)
    assert len(items) == 1 and items[0]['roles'] == ['미백']
    assert '세라마이드' not in items[0]['passage']
    assert canonical('세라마이드') != canonical('Ceramide NP')


def test_explicit_annotation_does_not_turn_all_bha_into_salicylic_acid():
    assert canonical('살리실산(BHA)') == canonical('Salicylic Acid')
    assert canonical('BHA').startswith('raw:')


def test_example_is_an_actual_tool_instruction_with_actual_role_labels():
    row = makeup(); profile = source_profile(row)
    skin = {'record_id': 'skincare:x', 'question': '관리', 'answer': '판테놀은 보습과 피부 장벽 관리에 고려합니다.'}
    prompt = build_prompt(profile, {'makeup': [row], 'skincare': [skin]})
    ctx = json.loads(prompt.messages[1]['content'].split('\n', 1)[1]);example = ctx['output_example']
    assert example['makeup_steps'][0]['method'] in row['answer']
    assert example['care_goals'] == ['보습', '장벽 관리']
    assert '작성합니다' not in str(example) and '설명합니다' not in str(example)
