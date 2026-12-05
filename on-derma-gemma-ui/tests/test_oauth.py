"""OAuth contract/security tests; provider HTTP and signing certificates are isolated."""
from datetime import timedelta
import json
import sqlite3
import time
from types import SimpleNamespace
from urllib.parse import parse_qs, urlparse

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from google.auth import crypt, jwt
import httpx
import pytest
from sqlalchemy import func, inspect, select

from backend import oauth
from backend.auth import COOKIE, digest, hash_password
from backend.config import settings
from backend.db import AuthSession, OAuthAttempt, SocialIdentity, User, make_database, now
from backend.main import create_app


@pytest.fixture
def oauth_config(monkeypatch, client):
    monkeypatch.setattr(settings, 'oauth_base_url', 'http://127.0.0.1')
    client.base_url = 'http://127.0.0.1'
    for provider in oauth.PROVIDERS:
        monkeypatch.setattr(settings, provider + '_client_id', provider + '-test-client')
        monkeypatch.setattr(settings, provider + '_client_secret', provider + '-test-secret')


@pytest.fixture
def signing(monkeypatch):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    public = key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode()
    monkeypatch.setattr(oauth, 'GoogleRequest', lambda: lambda *args, **kwargs: SimpleNamespace(status=200, data=json.dumps({'test-key': public}).encode()))
    signer = crypt.RSASigner.from_string(private, key_id='test-key')

    def token(expected_nonce, **changes):
        claims = {'iss': 'https://accounts.google.com', 'aud': 'google-test-client', 'sub': 'google-user-1', 'iat': int(time.time()), 'exp': int(time.time()) + 600, 'nonce': expected_nonce, 'name': '더마', 'email': 'derma@example.test', 'email_verified': True}
        return jwt.encode(signer, claims | changes).decode()
    return token


@pytest.fixture
def provider_http(monkeypatch, signing):
    real_client = httpx.Client
    scenario = {'email': 'derma@example.test', 'name': '더마', 'error': False, 'invalid_id': False, 'google_changes': {}}

    def handler(request):
        provider = next(key for key, value in oauth.PROVIDERS.items() if str(request.url) in (value['token'], value.get('profile')))
        if scenario['error']:
            return httpx.Response(500, json={'error': 'test upstream failure'})
        if str(request.url) == oauth.PROVIDERS[provider]['token']:
            data = parse_qs(request.content.decode())
            assert data['client_id'] == [provider + '-test-client']
            assert data['client_secret'] == [provider + '-test-secret']
            assert data['grant_type'] == ['authorization_code']
            assert data['code'] == ['fixture-code']
            assert data['redirect_uri'][0].endswith(f'/api/auth/oauth/{provider}/callback')
            if provider == 'naver':
                assert data['state'] == [scenario['state']]
            if provider == 'google':
                return httpx.Response(200, json={'id_token': signing(scenario['nonce'], name=scenario['name'], email=scenario['email'], **scenario['google_changes'])})
            return httpx.Response(200, json={'access_token': 'fixture-access-token'})
        assert request.headers['authorization'] == 'Bearer fixture-access-token'
        if provider == 'kakao':
            body = {'id': None if scenario['invalid_id'] else 12345, 'kakao_account': {'profile': {'nickname': scenario['name']}, 'email': scenario['email'], 'is_email_valid': True, 'is_email_verified': True}}
        else:
            body = {'resultcode': '00', 'response': {'id': None if scenario['invalid_id'] else 'naver-user-1', 'nickname': scenario['name'], 'email': scenario['email']}}
        return httpx.Response(200, json=body)

    monkeypatch.setattr(oauth.httpx, 'Client', lambda **kwargs: real_client(transport=httpx.MockTransport(handler), **kwargs))
    return scenario


def start(client, provider, scenario=None):
    response = client.post(f'/api/auth/oauth/{provider}/start')
    assert response.status_code == 200
    parsed = urlparse(response.json()['url'])
    params = {key: values[0] for key, values in parse_qs(parsed.query).items()}
    assert parsed.scheme + '://' + parsed.netloc + parsed.path == oauth.PROVIDERS[provider]['authorize']
    assert params['redirect_uri'] == str(client.base_url).rstrip('/') + f'/api/auth/oauth/{provider}/callback'
    assert 'HttpOnly' in response.headers['set-cookie'] and 'SameSite=lax' in response.headers['set-cookie']
    if scenario is not None:
        scenario.update(state=params['state'], nonce=params.get('nonce'))
    return params


def finish(client, provider, params, **changes):
    return client.get(f'/api/auth/oauth/{provider}/callback', params={'state': params['state'], 'code': 'fixture-code'} | changes, follow_redirects=False)


@pytest.mark.parametrize('provider', ['kakao', 'naver', 'google'])
def test_separate_frontend_receives_oauth_success_and_failure(client, oauth_config, provider_http, monkeypatch, provider):
    monkeypatch.setattr(settings, 'frontend_base_url', 'http://127.0.0.1:3000/')
    params = start(client, provider, provider_http)
    response = finish(client, provider, params)
    assert response.status_code == 303
    assert response.headers['location'] == 'http://127.0.0.1:3000/'
    assert client.get('/api/auth/me').json()['user']['provider'] == provider
    response = finish(client, provider, params)
    assert response.headers['location'] == 'http://127.0.0.1:3000/login?oauth_error=state'


@pytest.mark.parametrize('provider', ['kakao', 'naver', 'google'])
def test_provider_login_transfers_consultation_and_stable_id_recovers_account(client, profile, oauth_config, provider_http, provider):
    key = client.post('/api/sessions').json()['id']
    client.patch(f'/api/sessions/{key}/profile', json=profile.model_dump())
    guest = client.cookies.get('on_derma_gemma_guest')
    params = start(client, provider, provider_http)
    if provider == 'google':
        assert params['scope'] == 'openid email profile' and params['nonce']
    response = finish(client, provider, params)
    assert response.status_code == 303 and response.headers['location'] == '/'
    assert 'HttpOnly' in response.headers['set-cookie']
    auth = client.get('/api/auth/me').json()
    assert auth['user']['provider'] == provider and auth['session_id'] == key
    assert client.get(f'/api/sessions/{key}').json()['profile'] == profile.model_dump()
    other = TestClient(client.app, base_url=str(client.base_url))
    other.cookies.set('on_derma_gemma_guest', guest)
    assert other.get(f'/api/sessions/{key}').status_code == 404
    with client.app.state.factory() as db:
        user = db.get(User, auth['user']['id'])
        assert user.email is None and user.password_hash is None
        assert db.scalar(select(func.count()).select_from(OAuthAttempt)) == 0
    # A consumed authorization response must not create another login session.
    assert finish(client, provider, params).headers['location'].endswith('oauth_error=state')
    assert client.post('/api/auth/logout').status_code == 200
    provider_http['email'] = 'changed@example.test'
    params = start(client, provider, provider_http)
    assert finish(client, provider, params).headers['location'] == '/'
    restored = client.get('/api/auth/me').json()
    assert restored['user']['id'] == auth['user']['id']
    assert restored['user']['email'] == 'changed@example.test' and restored['session_id'] == key
    with client.app.state.factory() as db:
        assert db.scalar(select(func.count()).select_from(User)) == 1
        assert db.scalar(select(func.count()).select_from(AuthSession)) == 1


@pytest.mark.parametrize('provider', ['kakao', 'naver', 'google'])
def test_missing_profile_email_or_name_is_supported(client, oauth_config, provider_http, provider):
    provider_http.update(email=None, name=None)
    params = start(client, provider, provider_http)
    assert finish(client, provider, params).headers['location'] == '/'
    user = client.get('/api/auth/me').json()['user']
    assert user['email'] is None and user['name'] == oauth.PROVIDERS[provider]['name'] + ' 회원'


def test_matching_emails_do_not_merge_local_or_provider_accounts(client, oauth_config, provider_http):
    local = client.post('/api/auth/register', json={'email': 'derma@example.test', 'password': 'test-password', 'name': '이메일 회원'}).json()['user']
    client.post('/api/auth/logout')
    ids = {local['id']}
    for provider in oauth.PROVIDERS:
        params = start(client, provider, provider_http)
        assert finish(client, provider, params).headers['location'] == '/'
        ids.add(client.get('/api/auth/me').json()['user']['id'])
        client.post('/api/auth/logout')
    assert len(ids) == 4
    logged = client.post('/api/auth/login', json={'email': 'derma@example.test', 'password': 'test-password'}).json()
    assert logged['user']['id'] == local['id'] and logged['user']['provider'] == 'email'


def test_request_is_bound_to_browser_and_cannot_be_replayed(client, oauth_config, provider_http):
    params = start(client, 'kakao', provider_http)
    other = TestClient(client.app, base_url=str(client.base_url))
    assert finish(other, 'kakao', params).headers['location'].endswith('oauth_error=state')
    other.cookies.set('on_derma_gemma_oauth_kakao', 'wrong-browser')
    assert finish(other, 'kakao', params).headers['location'].endswith('oauth_error=state')
    wrong = params | {'state': 'wrong-state'}
    assert finish(other, 'kakao', wrong).headers['location'].endswith('oauth_error=state')
    assert finish(client, 'kakao', params).headers['location'] == '/'
    client.post('/api/auth/logout')
    assert finish(client, 'kakao', params).headers['location'].endswith('oauth_error=state')
    assert client.get('/api/auth/me').json()['user'] is None


@pytest.mark.parametrize('condition,reason', [('expired', 'state'), ('cancelled', 'cancelled'), ('no-code', 'provider'), ('upstream', 'provider'), ('invalid-id', 'provider')])
def test_failed_attempt_does_not_sign_in_or_leak_provider_errors(client, oauth_config, provider_http, condition, reason):
    params = start(client, 'kakao', provider_http)
    changes = {}
    if condition == 'expired':
        with client.app.state.factory.begin() as db:
            db.get(OAuthAttempt, digest(params['state'])).expires_at = now() - timedelta(seconds=1)
    elif condition == 'cancelled':
        changes = {'error': 'access_denied', 'code': ''}
    elif condition == 'no-code':
        changes = {'code': ''}
    else:
        provider_http['error' if condition == 'upstream' else 'invalid_id'] = True
    response = finish(client, 'kakao', params, **changes)
    assert response.headers['location'] == '/?view=login&oauth_error=' + reason
    assert response.headers['cache-control'] == 'no-store'
    assert COOKIE + '=' not in response.headers['set-cookie']
    assert client.get('/api/auth/me').json()['user'] is None
    with client.app.state.factory() as db:
        assert db.scalar(select(func.count()).select_from(User)) == 0


def test_disabled_providers_unknown_provider_and_origin_validation(client, oauth_config, monkeypatch):
    response = client.get('/api/auth/providers')
    assert all(row['enabled'] for row in response.json()['providers'])
    assert 'secret' not in response.text and 'client' not in response.text
    monkeypatch.setattr(settings, 'kakao_client_secret', '')
    assert client.post('/api/auth/oauth/kakao/start').status_code == 503
    assert client.post('/api/auth/oauth/unknown/start').status_code == 404
    assert client.get('/api/auth/oauth/unknown/callback').status_code == 404
    monkeypatch.setattr(settings, 'oauth_base_url', 'https://configured.example.test')
    assert client.post('/api/auth/oauth/google/start').status_code == 409
    monkeypatch.setattr(settings, 'oauth_base_url', 'http://external.example.test')
    assert not any(row['enabled'] for row in client.get('/api/auth/providers').json()['providers'])


def test_https_oauth_and_auth_cookies_are_secure(tmp_path, oauth_config, provider_http, monkeypatch):
    monkeypatch.setattr(settings, 'oauth_base_url', 'https://testserver')
    with TestClient(create_app(tmp_path / 'secure.sqlite', ai_enabled=False), base_url='https://testserver') as client:
        response = client.post('/api/auth/oauth/kakao/start')
        assert 'Secure' in response.headers['set-cookie']
        params = {key: values[0] for key, values in parse_qs(urlparse(response.json()['url']).query).items()}
        response = finish(client, 'kakao', params)
        assert response.headers['location'] == '/' and 'Secure' in response.headers['set-cookie']


def test_google_verifies_signed_token(signing):
    assert oauth.google_claims(signing('correct-nonce'), 'google-test-client', 'correct-nonce')['sub'] == 'google-user-1'


@pytest.mark.parametrize('changes', [{'aud': 'other-client'}, {'iss': 'https://attacker.example.test'}, {'exp': 1}, {'nonce': 'other-nonce'}])
def test_google_rejects_wrong_audience_issuer_expiry_and_nonce(signing, changes):
    with pytest.raises((ValueError, oauth.GoogleAuthError)):
        oauth.google_claims(signing('correct-nonce', **changes), 'google-test-client', 'correct-nonce')


def test_google_rejects_tampered_signature(signing):
    token = signing('correct-nonce').split('.')
    token[2] = ('A' if token[2][0] != 'A' else 'B') + token[2][1:]
    with pytest.raises((ValueError, oauth.GoogleAuthError)):
        oauth.google_claims('.'.join(token), 'google-test-client', 'correct-nonce')


def test_legacy_accounts_survive_nullable_migration_and_restart(tmp_path):
    path = tmp_path / 'legacy.sqlite'
    password = hash_password('legacy-password')
    with sqlite3.connect(path) as conn:
        conn.execute('CREATE TABLE users (id VARCHAR NOT NULL PRIMARY KEY, email VARCHAR NOT NULL UNIQUE, name VARCHAR NOT NULL, password_hash VARCHAR NOT NULL)')
        conn.execute('INSERT INTO users VALUES (?, ?, ?, ?)', ('old-user', 'legacy@example.test', '기존 회원', password))
    factory = make_database(path)
    with factory.begin() as db:
        db.add(User(id='social-user', email=None, name='간편 회원', password_hash=None))
        db.add(SocialIdentity(provider='kakao', subject='123', user_id='social-user', email=None))
    factory = make_database(path)
    assert all(col['nullable'] for col in inspect(factory.kw['bind']).get_columns('users') if col['name'] in ('email', 'password_hash'))
    with TestClient(create_app(path, ai_enabled=False)) as client:
        response = client.post('/api/auth/login', json={'email': 'legacy@example.test', 'password': 'legacy-password'})
        assert response.status_code == 200 and response.json()['user']['id'] == 'old-user'
    with factory() as db:
        assert db.get(User, 'old-user').password_hash == password
        assert db.get(User, 'social-user').password_hash is None


@pytest.mark.parametrize('provider', ['kakao', 'naver', 'google'])
def test_custom_nickname_is_preserved_when_provider_name_changes(client, oauth_config, provider_http, provider):
    provider_http['name'] = None
    assert finish(client, provider, start(client, provider, provider_http)).status_code == 303
    original = client.get('/api/auth/me').json()['user']
    assert original['name'] == oauth.PROVIDERS[provider]['name'] + ' 회원'
    assert client.patch('/api/auth/me', json={'name': '온더마닉네임'}).json()['user']['name'] == '온더마닉네임'
    client.post('/api/auth/logout')
    provider_http['name'] = '외부에서 바뀐 이름'
    assert finish(client, provider, start(client, provider, provider_http)).status_code == 303
    restored = client.get('/api/auth/me').json()['user']
    assert restored['id'] == original['id']
    assert restored['name'] == '온더마닉네임'


def test_placeholder_nickname_upgrades_on_next_login_and_account_can_withdraw(client, profile, oauth_config, provider_http):
    provider_http['name'] = None
    params = start(client, 'kakao', provider_http)
    assert params['scope'] == 'profile_nickname'
    assert finish(client, 'kakao', params).status_code == 303
    assert client.get('/api/auth/me').json()['user']['name'] == '카카오 회원'

    # Subsequent login after Kakao nickname consent upgrades placeholder to real nickname.
    client.post('/api/auth/logout')
    provider_http['name'] = '경섭'
    assert finish(client, 'kakao', start(client, 'kakao', provider_http)).status_code == 303
    assert client.get('/api/auth/me').json()['user']['name'] == '경섭'

    sid = client.post('/api/sessions').json()['id']
    client.patch(f'/api/sessions/{sid}/profile', json=profile.model_dump())

    res = client.delete('/api/auth/me')
    assert res.status_code == 200 and res.json()['deleted'] is True
    assert client.get('/api/auth/me').json()['user'] is None
    assert client.get(f'/api/sessions/{sid}').status_code == 404
    with client.app.state.factory() as db:
        assert db.scalar(select(func.count()).select_from(User)) == 0
        assert db.scalar(select(func.count()).select_from(SocialIdentity)) == 0
        assert db.scalar(select(func.count()).select_from(AuthSession)) == 0
