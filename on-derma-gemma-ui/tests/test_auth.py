from datetime import timedelta

from fastapi.testclient import TestClient

from backend.auth import COOKIE, digest
from backend.db import AuthSession, User, now
from backend.main import create_app

CREDENTIALS = {'email': 'derma@example.test', 'password': 'a-test-password'}


def test_signup_transfers_guest_consultation_and_relogin_recovers_it(client, profile):
    key = client.post('/api/sessions').json()['id']
    client.patch(f'/api/sessions/{key}/profile', json=profile.model_dump())
    guest = client.cookies.get('on_derma_gemma_guest')
    registered = client.post('/api/auth/register', json=CREDENTIALS | {'name': '더마'})
    assert registered.status_code == 201
    assert registered.json()['session_id'] == key
    assert 'HttpOnly' in registered.headers['set-cookie']
    assert client.get(f'/api/sessions/{key}').json()['profile'] == profile.model_dump()
    with client.app.state.factory() as db:
        user = db.get(User, registered.json()['user']['id'])
        assert user.password_hash != CREDENTIALS['password']
        assert CREDENTIALS['password'] not in user.password_hash
    other = TestClient(client.app)
    other.cookies.set('on_derma_gemma_guest', guest)
    assert other.get(f'/api/sessions/{key}').status_code == 404
    token = client.cookies.get(COOKIE)
    assert client.post('/api/auth/logout').status_code == 200
    assert client.get('/api/auth/me').json()['user'] is None
    assert client.get(f'/api/sessions/{key}').status_code == 404
    other.cookies.set(COOKIE, token)
    assert other.get('/api/auth/me').json()['user'] is None
    logged = client.post('/api/auth/login', json=CREDENTIALS)
    assert logged.json()['session_id'] == key
    assert client.get(f'/api/sessions/{key}').status_code == 200
    member_session = client.post('/api/sessions').json()['id']
    assert client.get(f'/api/sessions/{member_session}').status_code == 200
    assert client.get('/api/auth/me').json()['session_id'] == member_session


def test_invalid_credentials_and_duplicate_account(client):
    assert client.post('/api/auth/register', json=CREDENTIALS | {'name': '더마'}).status_code == 201
    assert client.post('/api/auth/register', json=CREDENTIALS | {'name': '중복'}).status_code == 409
    assert client.post('/api/auth/login', json=CREDENTIALS | {'password': 'wrong-password'}).status_code == 401
    assert client.post('/api/auth/login', json=CREDENTIALS | {'email': 'missing@example.test'}).status_code == 401
    assert client.post('/api/auth/register', json=CREDENTIALS | {'email': 'bad', 'name': '더마'}).status_code == 422
    assert client.post('/api/auth/register', json=CREDENTIALS | {'email': 'another@example.test', 'password': 'short', 'name': '더마'}).status_code == 422
    assert client.post('/api/auth/register', json=CREDENTIALS | {'email': 'another@example.test', 'name': '  '}).status_code == 422
    assert client.post('/api/auth/login', json=CREDENTIALS | {'email': ' DERMA@EXAMPLE.TEST '}).status_code == 200


def test_accounts_are_isolated_and_auth_expires(client):
    client.post('/api/auth/register', json=CREDENTIALS | {'name': '첫 계정'})
    key = client.post('/api/sessions').json()['id']
    other = TestClient(client.app)
    other.post('/api/auth/register', json=CREDENTIALS | {'email': 'other@example.test', 'name': '다른 계정'})
    assert other.get(f'/api/sessions/{key}').status_code == 404
    token = client.cookies.get(COOKIE)
    with client.app.state.factory.begin() as db:
        db.get(AuthSession, digest(token)).expires_at = now() - timedelta(seconds=1)
    assert client.get('/api/auth/me').json()['user'] is None
    assert client.get(f'/api/sessions/{key}').status_code == 404


def test_account_survives_restart_and_https_cookie_is_secure(tmp_path):
    path = tmp_path / 'auth.sqlite'
    with TestClient(create_app(path, ai_enabled=False), base_url='https://testserver') as client:
        registered = client.post('/api/auth/register', json=CREDENTIALS | {'name': '더마'})
        assert 'Secure' in registered.headers['set-cookie']
        client.patch('/api/auth/me', json={'name': '재시작 후 이름'})
        token = client.cookies.get(COOKIE)
    with TestClient(create_app(path, ai_enabled=False), base_url='https://testserver') as client:
        client.cookies.set(COOKIE, token)
        assert client.get('/api/auth/me').json()['user']['name'] == '재시작 후 이름'


def test_update_nickname_requires_owner_validates_and_survives_relogin(client):
    assert client.patch('/api/auth/me', json={'name': '새 이름'}).status_code == 401
    client.post('/api/auth/register', json=CREDENTIALS | {'name': '처음 이름'})
    user_id = client.get('/api/auth/me').json()['user']['id']
    other = TestClient(client.app)
    assert other.patch('/api/auth/me', json={'name': '다른 사람'}).status_code == 401
    for payload in ({'name': ''}, {'name': '   '}, {'name': '가' * 31}, {'name': '새 이름', 'id': user_id}):
        assert client.patch('/api/auth/me', json=payload).status_code == 422
    assert client.get('/api/auth/me').json()['user']['name'] == '처음 이름'
    updated = client.patch('/api/auth/me', json={'name': '  나의 더마  '})
    assert updated.status_code == 200
    assert updated.json()['user']['name'] == '나의 더마'
    assert updated.json()['user']['id'] == user_id
    client.post('/api/auth/logout')
    assert client.post('/api/auth/login', json=CREDENTIALS).json()['user']['name'] == '나의 더마'
