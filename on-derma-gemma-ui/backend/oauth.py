"""Server-side authorization code login for Kakao, Naver and Google."""
from datetime import timedelta
from functools import partial
import secrets
from urllib.parse import urlencode, urlparse
import uuid

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse
from google.auth.exceptions import GoogleAuthError
from google.auth.transport.requests import Request as GoogleRequest
from google.oauth2.id_token import verify_oauth2_token
import httpx
from sqlalchemy import delete
from sqlalchemy.exc import SQLAlchemyError

from backend.auth import digest, sign_in
from backend.config import settings
from backend.db import OAuthAttempt, SocialIdentity, User, now

PROVIDERS = {
    'kakao': {'name': '카카오', 'authorize': 'https://kauth.kakao.com/oauth/authorize', 'token': 'https://kauth.kakao.com/oauth/token', 'profile': 'https://kapi.kakao.com/v2/user/me'},
    'naver': {'name': '네이버', 'authorize': 'https://nid.naver.com/oauth2.0/authorize', 'token': 'https://nid.naver.com/oauth2.0/token', 'profile': 'https://openapi.naver.com/v1/nid/me'},
    'google': {'name': '구글', 'authorize': 'https://accounts.google.com/o/oauth2/v2/auth', 'token': 'https://oauth2.googleapis.com/token'},
}
ERRORS = {
    'unavailable': '간편 로그인을 일시적으로 사용할 수 없습니다. 잠시 후 다시 시도해 주세요.',
    'origin': '로그인 주소가 변경되었습니다. 설정된 서비스 주소에서 다시 시도해 주세요.',
    'state': '로그인 요청이 만료되었거나 확인되지 않았습니다. 다시 시도해 주세요.',
    'cancelled': '간편 로그인이 취소되었습니다. 원할 때 다시 시작할 수 있어요.',
    'provider': '로그인 서비스에 연결하지 못했습니다. 잠시 후 다시 시도해 주세요.',
}


def public_origin():
    origin = settings.oauth_base_url.rstrip('/')
    parsed = urlparse(origin)
    if parsed.username or parsed.password or not parsed.hostname or parsed.path or parsed.query or parsed.fragment:
        raise ValueError('OAUTH_BASE_URL은 경로가 없는 서비스 origin이어야 합니다.')
    if parsed.scheme != 'https' and not (parsed.scheme == 'http' and parsed.hostname in ('localhost', '127.0.0.1', '::1')):
        raise ValueError('외부 OAuth 주소는 HTTPS가 필요합니다.')
    return origin


def request_matches_origin(request: Request, origin: str) -> bool:
    if str(request.base_url).rstrip('/') == origin:
        return True
    if settings.frontend_base_url and settings.frontend_base_url.rstrip('/') == origin:
        client_origin = request.headers.get('x-client-origin', '').rstrip('/')
        hdr_origin = request.headers.get('origin', '').rstrip('/')
        fwd_host = request.headers.get('x-forwarded-host', '').split(',')[0].strip()
        fwd_proto = request.headers.get('x-forwarded-proto', 'https').split(',')[0].strip()
        fwd_origin = f'{fwd_proto}://{fwd_host}' if fwd_host else ''
        if client_origin:
            return client_origin == origin
        if hdr_origin:
            return hdr_origin == origin
        if fwd_origin:
            return fwd_origin == origin
    return False


def credentials(provider):
    return getattr(settings, f'{provider}_client_id'), getattr(settings, f'{provider}_client_secret')


def configured(provider):
    try:
        public_origin()
    except ValueError:
        return False
    return all(credentials(provider))


def google_claims(token, client_id, nonce):
    claims = verify_oauth2_token(token, partial(GoogleRequest(), timeout=10), client_id)
    if not isinstance(claims.get('nonce'), str) or not secrets.compare_digest(claims['nonce'], nonce):
        raise ValueError('Google nonce mismatch')
    return claims


def exchange_identity(provider, code, state, attempt):
    client_id, client_secret = credentials(provider)
    payload = {'grant_type': 'authorization_code', 'client_id': client_id, 'client_secret': client_secret, 'code': code, 'redirect_uri': attempt.redirect_uri}
    if provider == 'naver':
        payload['state'] = state
    with httpx.Client(timeout=10) as client:
        response = client.post(PROVIDERS[provider]['token'], data=payload)
        response.raise_for_status()
        tokens = response.json()
        if provider == 'google':
            claims = google_claims(tokens['id_token'], client_id, attempt.nonce)
            subject = claims.get('sub')
            name = claims.get('name')
            email = claims.get('email') if claims.get('email_verified') is True else None
        else:
            token = tokens.get('access_token')
            if not isinstance(token, str) or not token:
                raise ValueError('No access token')
            response = client.get(PROVIDERS[provider]['profile'], headers={'Authorization': f'Bearer {token}'})
            response.raise_for_status()
            profile = response.json()
            if provider == 'kakao':
                subject = profile.get('id')
                if isinstance(subject, bool) or not isinstance(subject, int) or subject <= 0:
                    raise ValueError('Invalid Kakao ID')
                subject = str(subject)
                account = profile.get('kakao_account') or {}
                prof = account.get('profile') or {}
                props = profile.get('properties') or {}
                name = prof.get('nickname') or props.get('nickname')
                email = account.get('email') if account.get('is_email_valid') is True and account.get('is_email_verified') is True else None
            else:
                if profile.get('resultcode') != '00':
                    raise ValueError('Naver profile error')
                data = profile.get('response', {})
                subject = data.get('id')
                name = data.get('nickname') or data.get('name')
                email = data.get('email')
    if not isinstance(subject, str) or not subject.strip() or len(subject) > 255:
        raise ValueError('No stable provider ID')
    name = name.strip()[:30] if isinstance(name, str) and name.strip() else PROVIDERS[provider]['name'] + ' 회원'
    email = email.strip().lower() if isinstance(email, str) and email.strip() else None
    return {'subject': subject, 'name': name, 'email': email}


def failure(provider, reason):
    location = (settings.frontend_base_url.rstrip('/') + '/login?' + urlencode({'oauth_error': reason})
                if settings.frontend_base_url else '/?' + urlencode({'view': 'login', 'oauth_error': reason}))
    response = RedirectResponse(location, status_code=303)
    response.delete_cookie('on_derma_gemma_oauth_' + provider)
    response.headers['Cache-Control'] = 'no-store'
    response.headers['Referrer-Policy'] = 'no-referrer'
    return response


def router(factory):
    routes = APIRouter(prefix='/api/auth')

    @routes.get('/providers')
    def providers():
        return {'providers': [{'id': key, 'name': value['name'], 'enabled': configured(key)} for key, value in PROVIDERS.items()]}

    @routes.post('/oauth/{provider}/start')
    def start(provider: str, request: Request):
        if provider not in PROVIDERS:
            raise HTTPException(404, '지원하지 않는 로그인입니다.')
        if not configured(provider):
            raise HTTPException(503, ERRORS['unavailable'])
        origin = public_origin()
        if not request_matches_origin(request, origin):
            raise HTTPException(409, ERRORS['origin'])
        state, browser, nonce = (secrets.token_urlsafe(32) for _ in range(3))
        redirect_uri = f'{origin}/api/auth/oauth/{provider}/callback'
        guest = request.cookies.get('on_derma_gemma_guest')
        with factory.begin() as db:
            db.execute(delete(OAuthAttempt).where(OAuthAttempt.expires_at <= now()))
            db.add(OAuthAttempt(state_hash=digest(state), provider=provider, browser_hash=digest(browser), expires_at=now() + timedelta(minutes=10), nonce=nonce, redirect_uri=redirect_uri, guest_owner=digest(guest) if guest else None))
        client_id, _ = credentials(provider)
        params = {'response_type': 'code', 'client_id': client_id, 'redirect_uri': redirect_uri, 'state': state}
        if provider in ('kakao', 'google'):
            params['prompt'] = 'select_account'
        if provider == 'kakao':
            params['scope'] = 'profile_nickname'
        if provider == 'google':
            params.update(scope='openid email profile', nonce=nonce)
        response = JSONResponse({'url': PROVIDERS[provider]['authorize'] + '?' + urlencode(params)})
        response.set_cookie('on_derma_gemma_oauth_' + provider, browser, max_age=600, httponly=True, secure=settings.secure_cookies or request.url.scheme == 'https', samesite='lax')
        response.headers['Cache-Control'] = 'no-store'
        return response

    @routes.get('/oauth/{provider}/callback')
    def callback(provider: str, request: Request, state: str = '', code: str = '', error: str = ''):
        if provider not in PROVIDERS:
            raise HTTPException(404, '지원하지 않는 로그인입니다.')
        browser = request.cookies.get('on_derma_gemma_oauth_' + provider, '')
        if not state or not browser:
            return failure(provider, 'state')
        # Consume only a matching, unexpired browser-bound request, atomically.
        with factory.begin() as db:
            attempt = db.scalar(delete(OAuthAttempt).where(OAuthAttempt.state_hash == digest(state), OAuthAttempt.provider == provider, OAuthAttempt.browser_hash == digest(browser), OAuthAttempt.expires_at > now()).returning(OAuthAttempt))
        if not attempt:
            return failure(provider, 'state')
        if error:
            return failure(provider, 'cancelled')
        if not code:
            return failure(provider, 'provider')
        if not configured(provider):
            return failure(provider, 'unavailable')
        try:
            identity = exchange_identity(provider, code, state, attempt)
        except (httpx.HTTPError, GoogleAuthError, ValueError, KeyError, TypeError, AttributeError):
            return failure(provider, 'provider')
        response = RedirectResponse(settings.frontend_base_url.rstrip('/') + '/' if settings.frontend_base_url else '/', status_code=303)
        try:
            with factory.begin() as db:
                social = db.get(SocialIdentity, (provider, identity['subject']))
                if social:
                    user = db.get(User, social.user_id)
                    # Keep custom user edits, but upgrade fallback placeholder names once real nickname arrives.
                    default_name = PROVIDERS[provider]['name'] + ' 회원'
                    if user and (not user.name or user.name == default_name) and identity['name'] != default_name:
                        user.name = identity['name']
                    social.email = identity['email']
                else:
                    user = User(id=str(uuid.uuid4()), email=None, name=identity['name'], password_hash=None)
                    db.add(user)
                    db.add(SocialIdentity(provider=provider, subject=identity['subject'], user_id=user.id, email=identity['email']))
                db.flush()
                sign_in(db, user, request, response, guest_owner=attempt.guest_owner)
        except SQLAlchemyError:
            # Never redirect with a partial login cookie if the transaction fails.
            return failure(provider, 'provider')
        response.delete_cookie('on_derma_gemma_oauth_' + provider)
        response.headers['Cache-Control'] = 'no-store'
        response.headers['Referrer-Policy'] = 'no-referrer'
        return response

    return routes
