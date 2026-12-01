import json
import subprocess
from types import SimpleNamespace

import httpx
import pytest

from ai.web_supplement import (
    WebSupplement,
    coverage_gaps,
    discover_cli,
    extract_cli_json,
    makeup_gaps,
    merge_supplement_into_guide,
)
from backend.schemas import Guide


def service(enabled=True):
    return WebSupplement(SimpleNamespace(gemini_enabled=enabled, gemini_api_key='test-secret', gemini_model='gemini-3.8-flash'))


def cli_service(provider='agy', command=''):
    return WebSupplement(SimpleNamespace(
        cli_enabled=True,
        cli_provider=provider,
        cli_command=command,
        cli_timeout=15,
        gemini_enabled=False,
        gemini_api_key=None,
        gemini_model='gemini-3.8-flash',
    ))


def grounded_response(url='https://pubmed.ncbi.nlm.nih.gov/16766489/'):
    finding = {'topic': '피지 관리', 'ingredient': '나이아신아마이드', 'summary': '시험 제형에서 피지 지표를 비교한 자료입니다.',
               'evidence_kind': 'human_trial', 'study_population': '지성 피부 시험 참여자',
               'studied_formulation': '2% 나이아신아마이드 제형', 'limitations': ['민감성 피부에 대한 직접 근거는 아닙니다.'],
               'source_urls': [url]}
    return {'steps': [
        {'type': 'google_search_result', 'result': [{'search_suggestions': '<div>Google 검색</div>'}]},
        {'type': 'model_output', 'content': [{'type': 'text', 'text': json.dumps({'findings': [finding], 'unanswered': []}),
                                             'annotations': [{'type': 'url_citation', 'url': url, 'title': 'PubMed'}]}]}]}


def test_oily_gap_remains_when_only_hydration_is_grounded(profile, guide_data):
    profile = profile.model_copy(update={'concerns': ['민감성'], 'makeup_discomfort': '이마가 번들거림', 'skin_type': '지성'})
    guide = Guide.model_validate(guide_data)
    refs = {'skincare': [{'record_id': 'skincare:test', 'concern': '민감성', 'answer': '판테놀은 보습을 위한 성분입니다.'}]}
    assert coverage_gaps(profile, guide, refs) == ['번들거림·피지 관리에 대한 성분 근거']
    refs['skincare'][0]['answer'] += ' 나이아신아마이드는 피지 분비를 조절합니다.'
    # An unselected ingredient appearing in the same source cannot close the gap.
    assert coverage_gaps(profile, guide, refs) == ['번들거림·피지 관리에 대한 성분 근거']
    guide.ingredient_candidates[0].name = '나이아신아마이드'
    assert coverage_gaps(profile, guide, refs) == []


def test_no_network_when_covered_or_disabled(monkeypatch, profile, guide_data):
    def fail(*args, **kwargs):
        pytest.fail('Unexpected external request')
    monkeypatch.setattr('ai.web_supplement.httpx.post', fail)
    guide = Guide.model_validate(guide_data)
    refs = {'skincare': [{'record_id': 'skincare:test', 'concern': '붉어짐', 'answer': '판테놀은 보습을 위한 성분입니다.'}]}
    assert service().run(profile, guide, refs)['status'] == 'not_needed'
    assert service(False).run(profile, guide, {})['status'] == 'disabled'


def test_grounded_json_request_and_source_validation(monkeypatch, profile, guide_data):
    def post(url, *, headers, json, timeout):
        assert headers['x-goog-api-key'] == 'test-secret'
        assert url.endswith('/v1beta/interactions')
        assert json['tools'] == [{'type': 'google_search'}]
        assert json['response_format']['schema']['properties']['findings']
        assert json['store'] is False
        assert profile.makeup_discomfort not in json['input']
        return httpx.Response(200, json=grounded_response(), request=httpx.Request('POST', url))
    monkeypatch.setattr('ai.web_supplement.httpx.post', post)
    result = service().run(profile, Guide.model_validate(guide_data), {})
    assert result['status'] == 'available'
    assert result['findings'][0]['sources'][0]['title'] == 'PubMed'
    assert result['findings'][0]['review_status'] == 'pending_review'
    assert result['search_suggestions'] == ['<div>Google 검색</div>']
    assert 'test-secret' not in json.dumps(result)


def test_model_url_without_grounding_cannot_become_evidence(profile):
    data = grounded_response()
    data['steps'][1]['content'][0]['annotations'] = []
    result = service().parse(data, profile)
    assert result['status'] == 'insufficient'
    assert not result['findings'] and result['unanswered']


def test_excluded_ingredient_and_unsafe_url_are_filtered(profile):
    profile = profile.model_copy(update={'excluded_ingredients': ['Niacinamide']})
    assert not service().parse(grounded_response(), profile)['findings']
    assert not service().parse(grounded_response('javascript:alert(1)'), profile)['findings']


@pytest.mark.parametrize('failure, expected', [('quota', 'quota_exceeded'), ('timeout', 'unavailable'), ('json', 'unavailable'), ('http', 'unavailable')])
def test_external_failure_keeps_local_guide(monkeypatch, profile, guide_data, failure, expected):
    def post(url, **kwargs):
        if failure == 'timeout':
            raise httpx.ReadTimeout('private-provider-error')
        code = 429 if failure == 'quota' else 503 if failure == 'http' else 200
        return httpx.Response(code, json={'error': 'private-provider-error'}, request=httpx.Request('POST', url))
    monkeypatch.setattr('ai.web_supplement.httpx.post', post)
    guide = Guide.model_validate(guide_data)
    before = guide.model_dump()
    result = service().run(profile, guide, {})
    assert result['status'] == expected and not result['findings']
    assert guide.model_dump() == before
    assert 'private-provider-error' not in json.dumps(result)


def test_extract_cli_json_handles_fenced_and_prefixed_stdout():
    raw = 'Loading Antigravity CLI...\n```json\n{"findings": [], "makeup_steps": [{"title": "단계", "method": "방법"}], "unanswered": []}\n```\nDone.'
    parsed = extract_cli_json(raw)
    assert parsed['makeup_steps'] == [{'title': '단계', 'method': '방법'}]


def test_cli_subprocess_stdin_stdout_and_direct_guide_merge(monkeypatch, profile, guide_data):
    monkeypatch.setattr('ai.web_supplement.shutil.which', lambda binary, **kw: '/usr/local/bin/agy' if binary == 'agy' else None)
    captured = {}

    def fake_run(argv, *, input, text, capture_output, timeout, encoding, check):
        captured['argv'] = argv
        captured['stdin'] = input
        payload = {
            'profile_summary': '지성·민감성 피부를 위한 CLI 보완 요약입니다.',
            'care_goals': ['피지 분비와 수분 균형을 함께 관리합니다.'],
            'findings': [{
                'topic': '피지 조절',
                'ingredient': '나이아신아마이드',
                'summary': '2% 나이아신아마이드 제형에서 피지 분비 지표를 확인한 인체적용시험입니다.',
                'evidence_kind': 'human_trial',
                'study_population': '지성 피부 성인 참여자',
                'studied_formulation': '2% 나이아신아마이드 보습 제형',
                'limitations': ['모든 시판 제형에 동일하게 일반화할 수는 없습니다.'],
                'sources': [{'url': 'https://pubmed.ncbi.nlm.nih.gov/16766489/', 'title': 'PubMed 16766489'}],
            }],
            'makeup_steps': [{
                'title': '번들거림 부위 정돈',
                'method': '소량의 베이스를 퍼프로 얇게 펴 바른 뒤 유분이 올라오는 부위를 가볍게 두드려 정돈합니다.',
            }],
            'unanswered': [],
        }
        return subprocess.CompletedProcess(argv, 0, stdout=f"```json\n{json.dumps(payload, ensure_ascii=False)}\n```", stderr='',)

    monkeypatch.setattr('ai.web_supplement.subprocess.run', fake_run)
    profile = profile.model_copy(update={'concerns': ['민감성'], 'primary_concern': '민감성', 'makeup_discomfort': '이마가 번들거림', 'skin_type': '지성'})
    guide = Guide.model_validate(guide_data)
    guide.makeup_steps = guide.makeup_steps[:1]
    assert makeup_gaps(profile, guide)
    supp = cli_service('agy').run(profile, guide, {})
    assert supp['provider'] == 'agy_cli'
    assert supp['status'] == 'available'
    assert captured['argv'][0] == '/usr/local/bin/agy'
    assert 'concerns' in captured['stdin']
    evidence = []
    merged = merge_supplement_into_guide(profile, guide, supp, evidence)
    assert any(c.name == '나이아신아마이드' for c in merged.ingredient_candidates)
    assert len(merged.makeup_steps) == 2
    assert supp['merged_into_guide'] is True
    assert '나이아신아마이드' in supp['merged_ingredients']
    assert any(e['record_id'].startswith('supplement:') for e in evidence)


def test_cli_fallback_guide_recovers_when_local_model_fails(monkeypatch, profile):
    monkeypatch.setattr('ai.web_supplement.shutil.which', lambda binary, **kw: '/usr/local/bin/gemini' if binary == 'gemini' else None)

    def fake_run(argv, *, input, text, capture_output, timeout, encoding, check):
        payload = {
            'profile_summary': '복합성 피부의 붉어짐 고민을 고려한 베이스 가이드입니다.',
            'care_goals': ['마찰을 줄이고 보습을 유지합니다.'],
            'findings': [{
                'topic': '보습 관리',
                'ingredient': '판테놀',
                'summary': '판테놀 보습 관리 근거입니다.',
                'evidence_kind': 'human_trial',
                'study_population': '성인 시험군',
                'studied_formulation': '판테놀 함유 보습제',
                'limitations': ['개인차가 있을 수 있습니다.'],
                'sources': [{'url': 'https://pubmed.ncbi.nlm.nih.gov/12874082/', 'title': 'PubMed'}],
            }],
            'makeup_steps': [{
                'title': '얇은 밀착 베이스',
                'method': '퍼프로 소량을 나누어 두드리듯 얇게 펴 바릅니다.',
            }],
            'unanswered': [],
        }
        return subprocess.CompletedProcess(argv, 0, stdout=json.dumps(payload, ensure_ascii=False), stderr='')

    monkeypatch.setattr('ai.web_supplement.subprocess.run', fake_run)
    guide, supp, extra_evidence = cli_service('gemini').fallback_guide(profile, {})
    assert supp['fallback_used'] is True
    assert len(guide.makeup_steps) >= 2
    assert guide.ingredient_candidates[0].name == '판테놀'
    assert len(extra_evidence) >= 1
