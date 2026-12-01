from datetime import timedelta
import time

from fastapi.testclient import TestClient

from backend.db import Analysis, Consultation, now
from backend.main import create_app
from tests.conftest import TestPipeline, wait_result


def start(client, profile):
    key = client.post('/api/sessions').json()['id']
    assert client.patch(f'/api/sessions/{key}/profile', json=profile.model_dump()).status_code == 200
    return key


def test_analysis_restore_and_product_only_update(client, profile):
    key = start(client, profile)
    job = client.post(f'/api/sessions/{key}/analyses').json()
    duplicate = client.post(f'/api/sessions/{key}/analyses').json()
    assert job['id'] == duplicate['id']
    assert client.patch(f'/api/sessions/{key}/profile', json=profile.model_dump()).status_code == 409
    assert wait_result(client, job['id'])['status'] == 'completed'
    profile.budget = 20000
    client.patch(f'/api/sessions/{key}/profile', json=profile.model_dump())
    second = client.post(f'/api/sessions/{key}/analyses').json()
    result = wait_result(client, second['id'])['result']
    assert result['profile']['budget'] == 20000
    assert client.app.state.runtime['pipeline'].runs == 1
    restored = client.get(f'/api/sessions/{key}').json()
    assert restored['profile_version'] == 2
    assert len(restored['analyses']) == 2
    profile.tools = ['브러시']
    client.patch(f'/api/sessions/{key}/profile', json=profile.model_dump())
    third = client.post(f'/api/sessions/{key}/analyses').json()
    assert '브러시' in wait_result(client, third['id'])['result']['guide']['profile_summary']
    assert client.app.state.runtime['pipeline'].runs == 2


def test_owner_expiry_and_messages(client, profile):
    key = start(client, profile)
    job = client.post(f'/api/sessions/{key}/analyses').json()
    wait_result(client, job['id'])
    other = TestClient(client.app)
    assert other.get(f'/api/sessions/{key}').status_code == 404
    assert other.get(f'/api/analyses/{job["id"]}').status_code == 404
    follow = client.post(f'/api/sessions/{key}/messages', json={'content': '퍼프 사용법 알려줘'}).json()
    assert wait_result(client, follow['id'])['status'] == 'completed'
    assert len(client.get(f'/api/sessions/{key}').json()['messages']) == 2
    with client.app.state.factory.begin() as db:
        db.get(Consultation, key).expires_at = now() - timedelta(seconds=1)
    assert client.get(f'/api/sessions/{key}').status_code == 404


def test_old_guides_refresh_once_and_failed_web_supplements_can_retry(client, profile, monkeypatch):
    key = start(client, profile)
    wait_result(client, client.post(f'/api/sessions/{key}/analyses').json()['id'])
    pipe = client.app.state.runtime['pipeline']
    original = pipe.run
    monkeypatch.setattr(pipe, 'cache_version', 'hybrid-v1', raising=False)
    monkeypatch.setattr(pipe, 'web_supplement', type('Web', (), {'enabled': True})(), raising=False)
    statuses = iter(['quota_exceeded', 'available'])

    def upgraded(*args, **kwargs):
        return original(*args, **kwargs) | {'pipeline_version': 'hybrid-v1', 'external_supplement': {'status': next(statuses)}}

    monkeypatch.setattr(pipe, 'run', upgraded)
    for status in ('quota_exceeded', 'available', 'available'):
        result = wait_result(client, client.post(f'/api/sessions/{key}/analyses').json()['id'])
        assert result['status'] == 'completed'
        assert result['result']['external_supplement']['status'] == status
    assert pipe.runs == 3  # legacy guide, failed supplement, successful retry; then reuse


def test_missing_setup_and_invalid_inputs(tmp_path, profile):
    with TestClient(create_app(tmp_path / 'disabled.sqlite', ai_enabled=False)) as client:
        key = client.post('/api/sessions').json()['id']
        invalid = profile.model_dump() | {'primary_concern': '선택하지 않은 고민'}
        assert client.patch(f'/api/sessions/{key}/profile', json=invalid).status_code == 422
        unknown_tool = profile.model_dump() | {'tools': ['정의되지 않은 도구']}
        assert client.patch(f'/api/sessions/{key}/profile', json=unknown_tool).status_code == 422
        client.patch(f'/api/sessions/{key}/profile', json=profile.model_dump())
        assert client.post(f'/api/sessions/{key}/analyses').status_code == 503


def test_restart_marks_interrupted_analysis(tmp_path, profile):
    path = tmp_path / 'restart.sqlite'
    app = create_app(path, ai_enabled=False)
    with app.state.factory.begin() as db:
        db.add(Analysis(id='interrupted', session_id='example', profile_version=1, profile=profile.model_dump(), status='running'))
    with TestClient(create_app(path, ai_enabled=False)) as client:
        with client.app.state.factory() as db:
            assert db.get(Analysis, 'interrupted').status == 'failed'


def test_failed_generation_retry_changes_seed_and_resets_for_new_profile(tmp_path, profile):
    class FailingOnce(TestPipeline):
        def __init__(self, factory):
            super().__init__(factory)
            self.seeds = []

        def run(self, profile, progress, seed=42):
            self.seeds.append(seed)
            if len(self.seeds) == 1:
                raise ValueError('모델 출력 검증 실패')
            return super().run(profile, progress, seed=seed)

    app = create_app(tmp_path / 'retry.sqlite', pipeline_factory=FailingOnce, ai_enabled=True)
    with TestClient(app) as client:
        for _ in range(100):
            if client.get('/api/health').json()['ai'] == 'ready':
                break
            time.sleep(0.01)
        key = start(client, profile)
        first = client.post(f'/api/sessions/{key}/analyses').json()
        assert wait_result(client, first['id'])['status'] == 'failed'
        retry = client.post(f'/api/sessions/{key}/analyses').json()
        assert wait_result(client, retry['id'])['status'] == 'completed'
        profile.tools = ['손']
        client.patch(f'/api/sessions/{key}/profile', json=profile.model_dump())
        changed = client.post(f'/api/sessions/{key}/analyses').json()
        assert wait_result(client, changed['id'])['status'] == 'completed'
        assert app.state.runtime['pipeline'].seeds == [42, 44, 42]


def test_products_require_guide_and_explicit_preferences(client, profile):
    key = start(client, profile)
    assert client.post(f'/api/sessions/{key}/products', json={'product_category': 'cream', 'budget': 30000}).status_code == 409
    profile.product_category, profile.budget = None, None
    client.patch(f'/api/sessions/{key}/profile', json=profile.model_dump())
    first = wait_result(client, client.post(f'/api/sessions/{key}/analyses').json()['id'])['result']
    assert first['profile']['product_category'] is None
    assert client.post(f'/api/sessions/{key}/products', json={'product_category': 'cream'}).status_code == 422
    assert client.post(f'/api/sessions/{key}/products', json={'product_category': 'foundation', 'budget': 30000}).status_code == 422
    assert client.post(f'/api/sessions/{key}/products', json={'product_category': 'cream', 'budget': -1}).status_code == 422
    for category, budget in [('cream', 30000), ('serum', None), ('toner', None), ('lotion', None), ('mist_oil', None), ('set', None), ('cream', 0)]:
        response = client.post(f'/api/sessions/{key}/products', json={'product_category': category, 'budget': budget})
        assert response.status_code == 200
        result = response.json()['result']
        assert result['guide'] == first['guide'] and result['evidence'] == first['evidence']
        assert result['profile']['product_category'] == category and result['profile']['budget'] == budget
    assert client.app.state.runtime['pipeline'].runs == 1
    restored = client.get(f'/api/sessions/{key}').json()
    assert restored['profile']['budget'] == 0
    other = TestClient(client.app)
    assert other.post(f'/api/sessions/{key}/products', json={'product_category': 'cream', 'budget': 30000}).status_code == 404
    profile.tools = ['손']
    client.patch(f'/api/sessions/{key}/profile', json=profile.model_dump())
    assert client.post(f'/api/sessions/{key}/products', json={'product_category': 'cream', 'budget': 30000}).status_code == 409


def test_profile_accepts_all_seven_concerns(client, profile):
    concerns = ['여드름', '민감성', '붉어짐', '색소침착', '모공', '주름', '탄력']
    key = client.post('/api/sessions').json()['id']
    payload = profile.model_dump() | {'concerns': concerns, 'primary_concern': '모공'}
    response = client.patch(f'/api/sessions/{key}/profile', json=payload)
    assert response.status_code == 200
    restored = client.get(f'/api/sessions/{key}').json()['profile']
    assert restored['concerns'] == concerns
    assert restored['primary_concern'] == '모공'


def test_recent_sessions_list_owned_history_and_hide_foreign_expired(client, profile):
    first = start(client, profile)
    wait_result(client, client.post(f'/api/sessions/{first}/analyses').json()['id'])
    second_profile = profile.model_copy(update={'concerns': ['모공'], 'primary_concern': '모공', 'makeup_discomfort': '코에 화장이 끼어요'})
    second = start(client, second_profile)
    wait_result(client, client.post(f'/api/sessions/{second}/analyses').json()['id'])
    empty = client.post('/api/sessions').json()['id']
    recent = client.get('/api/sessions').json()['sessions']
    saved = [row for row in recent if row['has_profile']]
    assert [row['id'] for row in saved] == [second, first]
    assert all(row['has_guide'] for row in saved)
    assert saved[0]['title'] == '모공 · 코에 화장이 끼어요'
    assert next(row for row in recent if row['id'] == empty)['has_guide'] is False
    other = TestClient(client.app)
    assert other.get('/api/sessions').json() == {'sessions': []}
    foreign = other.post('/api/sessions').json()['id']
    assert {row['id'] for row in other.get('/api/sessions').json()['sessions']} == {foreign}
    assert other.get(f'/api/sessions/{first}').status_code == 404
    edited = second_profile.model_dump() | {'makeup_discomfort': '다른 불편함'}
    client.patch(f'/api/sessions/{second}/profile', json=edited)
    assert next(row for row in client.get('/api/sessions').json()['sessions'] if row['id'] == second)['has_guide'] is False
    with client.app.state.factory.begin() as db:
        db.get(Consultation, first).expires_at = now() - timedelta(seconds=1)
    assert {row['id'] for row in client.get('/api/sessions').json()['sessions']} == {second, empty}


def test_recent_guide_history_survives_login_and_server_restart(tmp_path, profile):
    from backend.auth import COOKIE
    path = tmp_path / 'history.sqlite'
    credentials = {'email': 'history@example.test', 'password': 'history-test-password'}
    with TestClient(create_app(path, pipeline_factory=TestPipeline, ai_enabled=True)) as client:
        for _ in range(100):
            if client.get('/api/health').json()['ai'] == 'ready':
                break
            time.sleep(.01)
        keys = []
        for _ in range(2):
            key = start(client, profile)
            keys.append(key)
            wait_result(client, client.post(f'/api/sessions/{key}/analyses').json()['id'])
        client.post('/api/auth/register', json=credentials | {'name': '상담 기록 테스트'})
        assert {row['id'] for row in client.get('/api/sessions').json()['sessions']} == set(keys)
        client.post('/api/auth/logout')
        assert client.get('/api/sessions').json() == {'sessions': []}
        client.post('/api/auth/login', json=credentials)
        token = client.cookies.get(COOKIE)
    with TestClient(create_app(path, ai_enabled=False)) as restored:
        restored.cookies.set(COOKIE, token)
        assert {row['id'] for row in restored.get('/api/sessions').json()['sessions']} == set(keys)
        assert all(row['has_guide'] for row in restored.get('/api/sessions').json()['sessions'])
        for key in keys:
            assert restored.get(f'/api/sessions/{key}').json()['analyses'][-1]['status'] == 'completed'


def test_delete_consultation_is_owned_atomic_and_preserves_other_history(client, profile):
    from sqlalchemy import select
    from backend.db import Message
    key = start(client, profile)
    wait_result(client, client.post(f'/api/sessions/{key}/analyses').json()['id'])
    wait_result(client, client.post(f'/api/sessions/{key}/messages', json={'content': '퍼프 사용법 알려줘'}).json()['id'])
    keep = start(client, profile)
    other = TestClient(client.app)
    assert other.delete(f'/api/sessions/{key}').status_code == 404
    with client.app.state.factory.begin() as db:
        db.add(Analysis(id='busy-delete', session_id=key, profile_version=1, profile=profile.model_dump(), status='running'))
    assert client.delete(f'/api/sessions/{key}').status_code == 409
    with client.app.state.factory.begin() as db:
        db.get(Analysis, 'busy-delete').status = 'failed'
    assert client.delete(f'/api/sessions/{key}').status_code == 204
    assert client.get(f'/api/sessions/{key}').status_code == 404
    assert client.get(f'/api/sessions/{keep}').status_code == 200
    assert client.delete(f'/api/sessions/{key}').status_code == 404
    assert key not in {row['id'] for row in client.get('/api/sessions').json()['sessions']}
    with client.app.state.factory() as db:
        assert db.get(Consultation, key) is None
        assert not list(db.scalars(select(Analysis).where(Analysis.session_id == key)))
        assert not list(db.scalars(select(Message).where(Message.session_id == key)))
