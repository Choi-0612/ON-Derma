from itertools import product
import hashlib
import json
from pathlib import Path

import pytest

from ai.guide_contract import dataset_question
from backend.schemas import Profile
from backend.skin_type import AXES, QUESTIONS, VERSION, LEGACY_VERSION, CHARACTERS
from tests.conftest import wait_result


def submission(value=1):
    return {"version": VERSION, "answers": {q["id"]: value for q in QUESTIONS}}


def test_questionnaire_is_available_without_model_or_account(client):
    response = client.get('/api/skin-type/questions')
    assert response.status_code == 200
    data = response.json()
    assert data['version'] == VERSION
    assert len(data['questions']) == 16
    assert len({q['id'] for q in data['questions']}) == 16
    assert all(sum(q['axis'] == axis['id'] for q in data['questions']) == 4 for axis in AXES)
    assert all(len(q['options']) == len(q['scores']) for q in data['questions'])
    assert [[q['source']['item'] for q in data['questions'] if q['axis'] == axis['id']] for axis in AXES] == [[4, 7, 8, 10], [1, 2, 12, 14], [1, 2, 7, 4], [12, 13, 14, 17]]
    assert all(q['source']['url'].endswith('0343028.s001') for q in data['questions'])
    assert not any('주름' in q['text'] for q in data['questions'] if q['axis'] == 'WT')
    assert '공식 BSTI' in data['notice'] and '검증하지 않았어요' in data['notice']


def test_all_sixteen_type_combinations(client):
    codes, names, images = set(), set(), set()
    for sides in product((0, 1), repeat=4):
        data = submission()
        for axis, side in zip(AXES, sides):
            for q in QUESTIONS:
                if q['axis'] == axis['id']:
                    data['answers'][q['id']] = 4 if side else 1
        result = client.post('/api/skin-type/assess', json=data).json()
        expected = ''.join(axis['high' if side else 'low'] for axis, side in zip(AXES, sides))
        assert result['code'] == expected
        assert all(axis['status'] == 'directional' for axis in result['axes'])
        codes.add(result['code'])
        names.add(result['character']['name'])
        images.add(result['character']['image'])
    assert len(codes) == 16
    assert {'DRNT', 'OSPW', 'DSPT', 'ORNW'} <= codes
    assert len(names) == 16 and len(images) == 16


def test_unknown_answers_are_not_neutral_or_a_default_type(client):
    result = client.post('/api/skin-type/assess', json=submission(None)).json()
    assert result['code'] is None and result['display_code'] == '????'
    assert result['basic_skin_type'] == '모름'
    assert result['character'] is None
    assert all(axis['status'] == 'insufficient' and axis['mean'] is None and axis['answered'] == 0 for axis in result['axes'])
    data = submission(4)
    data['answers'].update(od3=None, od4=None)
    result = client.post('/api/skin-type/assess', json=data).json()
    assert result['display_code'] == '?SPW'
    assert result['axes'][0]['answered'] == 2 and result['axes'][0]['letter'] is None
    data['answers']['od3'] = 4
    assert client.post('/api/skin-type/assess', json=data).json()['code'] == 'OSPW'


def test_ties_are_withheld_and_borderline_answers_are_labeled(client):
    data = submission(1)
    data['answers'].update(od3=4, od4=4)
    result = client.post('/api/skin-type/assess', json=data).json()
    assert result['code'] is None and result['display_code'] == '?RNT'
    assert result['axes'][0]['status'] == 'tied'
    data['answers']['od4'] = 3
    result = client.post('/api/skin-type/assess', json=data).json()
    assert result['code'] == 'DRNT'
    assert result['axes'][0]['status'] == 'borderline'
    assert result['axes'][0]['mean'] == 2.25


@pytest.mark.parametrize('value', [0, 5, -1, True, '4', 1.5, [], {}])
def test_invalid_answer_values_are_rejected(client, value):
    data = submission()
    data['answers']['od1'] = value
    assert client.post('/api/skin-type/assess', json=data).status_code == 422


def test_missing_unknown_question_or_client_result_is_rejected(client):
    data = submission()
    del data['answers']['od1']
    assert client.post('/api/skin-type/assess', json=data).status_code == 422
    data['answers']['made_up'] = 1
    assert client.post('/api/skin-type/assess', json=data).status_code == 422
    assert client.post('/api/skin-type/assess', json=submission() | {'version': 'other'}).status_code == 422
    assert client.post('/api/skin-type/assess', json=submission() | {'code': 'OSPW'}).status_code == 422


def test_answers_are_saved_with_owned_profile_and_recomputed(client, profile):
    key = client.post('/api/sessions').json()['id']
    payload = profile.model_dump() | {'skin_type': '지성', 'skin_type_assessment': submission()}
    response = client.patch(f'/api/sessions/{key}/profile', json=payload)
    assert response.status_code == 200
    saved = client.get(f'/api/sessions/{key}').json()['profile']
    assert saved['skin_type'] == '건성'
    assert saved['skin_type_assessment'] == submission()
    assert client.post('/api/skin-type/assess', json=saved['skin_type_assessment']).json()['code'] == 'DRNT'
    payload['skin_type_assessment'] = submission(None)
    assert client.patch(f'/api/sessions/{key}/profile', json=payload).json()['profile']['skin_type'] == '모름'
    # Manual type selection clears the derived source rather than silently using stale answers.
    payload.update(skin_type='복합성', skin_type_assessment=None)
    assert client.patch(f'/api/sessions/{key}/profile', json=payload).json()['profile']['skin_type'] == '복합성'


def test_new_assessment_invalidates_guide_even_when_basic_type_is_unchanged(client, profile):
    key = client.post('/api/sessions').json()['id']
    payload = profile.model_dump() | {'skin_type_assessment': submission()}
    client.patch(f'/api/sessions/{key}/profile', json=payload)
    first = client.post(f'/api/sessions/{key}/analyses').json()
    assert wait_result(client, first['id'])['status'] == 'completed'
    payload['skin_type_assessment']['answers'].update(pn1=4, pn2=4, pn3=4, pn4=4)
    updated = client.patch(f'/api/sessions/{key}/profile', json=payload).json()
    assert updated['profile']['skin_type'] == '건성'
    second = client.post(f'/api/sessions/{key}/analyses').json()
    assert wait_result(client, second['id'])['status'] == 'completed'
    assert client.app.state.runtime['pipeline'].runs == 2


def test_generated_prompt_has_interpretation_and_uncertainty(profile):
    data = submission(4)
    data['answers'].update(od3=None, od4=None)
    updated = Profile.model_validate(profile.model_dump() | {'skin_type_assessment': data})
    prompt = dataset_question(updated)
    assert '?SPW' in prompt and '색소침착 경향' in prompt
    assert '유분·건조' in prompt and '검증되지 않은 자기보고 추정' in prompt
    assert '현재 주름이 있다고 해석하지 마세요' in prompt
    assert dataset_question(profile).find('간이 설문') == -1


def test_passive_smoking_has_original_half_point_score(client):
    data = submission(1)
    data['answers']['wt3'] = 5
    result = client.post('/api/skin-type/assess', json=data)
    assert result.status_code == 200
    assert result.json()['axes'][3]['mean'] == 1.38
    data['answers']['wt1'] = 5
    assert client.post('/api/skin-type/assess', json=data).status_code == 422


def test_original_unsure_choice_does_not_count_as_observed_skin(client):
    data = submission(4)
    data['answers'].update(pn3=None, pn4=2)
    result = client.post('/api/skin-type/assess', json=data).json()
    assert result['axes'][2]['answered'] == 2
    assert result['display_code'] == 'OS?W'


def test_legacy_answers_keep_original_semantics(client):
    data = submission(4) | {'version': LEGACY_VERSION}
    data['answers'].update(pn1=None, pn4=2)
    old = client.post('/api/skin-type/assess', json=data).json()
    new = client.post('/api/skin-type/assess', json=data | {'version': VERSION}).json()
    assert old['version'] == LEGACY_VERSION and old['legacy'] is True
    assert old['axes'][2]['answered'] == 3 and old['code'] == 'OSPW'
    assert new['axes'][2]['answered'] == 2 and new['code'] is None
    data['answers']['wt3'] = 5
    assert client.post('/api/skin-type/assess', json=data).status_code == 422


def test_archived_character_references_match_pinned_repository():
    root = Path(__file__).resolve().parents[1]
    manifest = json.loads((root / 'docs/skin-type-character-sources.json').read_text())
    assert manifest['commit'] == 'fc0561c766aebaab4b2973e3cfae41c7511adf00'
    assert len(manifest['files']) == 8
    for item in manifest['files']:
        data = (root / manifest['reference_directory'] / item['file']).read_bytes()
        assert hashlib.sha256(data).hexdigest() == item['sha256']
        assert hashlib.sha1(f'blob {len(data)}\0'.encode() + data).hexdigest() == item['git_blob_sha']


def test_each_generated_character_is_saved_and_used_by_one_type():
    root = Path(__file__).resolve().parents[1]
    manifest = json.loads((root / 'docs/skin-type-generated-assets.json').read_text())
    assert manifest['method'] == 'built-in image_gen'
    assert {record['code'] for record in manifest['images']} == set(CHARACTERS)
    assert len(manifest['images']) == 16
    assert len({record['sha256'] for record in manifest['images']}) == 16
    assert len(list((root / 'frontend/src/assets/skin-types').glob('*.png'))) == 16
    for record in manifest['images']:
        data = (root / 'frontend/src/assets/skin-types' / record['file']).read_bytes()
        assert data.startswith(b'\x89PNG\r\n\x1a\n')
        assert data[25] == 6  # RGBA PNG; transparent edges were inspected during generation QA.
        assert hashlib.sha256(data).hexdigest() == record['sha256']
        assert CHARACTERS[record['code']][0] == record['file']
        assert sum(character[0] == record['file'] for character in CHARACTERS.values()) == 1
