"""Email/password accounts and opaque, revocable HttpOnly sessions."""
from datetime import timedelta
import hashlib
import re
import secrets
import uuid

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError

from backend.config import settings
from backend.db import Analysis, AuthSession, Consultation, Message, SocialIdentity, User, now

COOKIE = 'on_derma_gemma_auth'
MAX_AGE = 7 * 24 * 60 * 60


class Credentials(BaseModel):
    model_config = ConfigDict(extra='forbid')
    email: str = Field(max_length=254)
    password: str = Field(min_length=8, max_length=128)

    @field_validator('email')
    @classmethod
    def email_address(cls, value):
        value = value.strip().lower()
        if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', value):
            raise ValueError('올바른 이메일 주소를 입력해 주세요.')
        return value


class Registration(Credentials):
    name: str = Field(min_length=1, max_length=30)

    @field_validator('name')
    @classmethod
    def display_name(cls, value):
        value = value.strip()
        if not value:
            raise ValueError('닉네임을 입력해 주세요.')
        return value


class NicknameUpdate(BaseModel):
    model_config = ConfigDict(extra='forbid')
    name: str = Field(min_length=1, max_length=30)

    @field_validator('name')
    @classmethod
    def display_name(cls, value):
        value = value.strip()
        if not value:
            raise ValueError('닉네임을 입력해 주세요.')
        return value


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def hash_password(password, salt=None):
    salt = salt or secrets.token_hex(16)
    value = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1).hex()
    return salt + ':' + value


def current_user(db, request):
    token = request.cookies.get(COOKIE)
    session = db.get(AuthSession, digest(token)) if token else None
    return db.get(User, session.user_id) if session and session.expires_at > now() else None


def consultation_owner(db, request):
    user = current_user(db, request)
    if user:
        return digest('member:' + user.id)
    token = request.cookies.get('on_derma_gemma_guest')
    return digest(token) if token else None


def user_dict(db, user):
    identity = db.scalar(select(SocialIdentity).where(SocialIdentity.user_id == user.id))
    return {'id': user.id, 'email': identity.email if identity else user.email, 'name': user.name, 'provider': identity.provider if identity else 'email'}


def auth_result(db, user):
    session_id = db.scalar(select(Consultation.id).where(Consultation.owner == digest('member:' + user.id), Consultation.expires_at > now()).order_by(Consultation.expires_at.desc())) if user else None
    return {'user': user_dict(db, user) if user else None, 'session_id': session_id}


def sign_in(db, user, request, response, guest_owner=None):
    old_token = request.cookies.get(COOKIE)
    if old_token:
        db.execute(delete(AuthSession).where(AuthSession.token_hash == digest(old_token)))
    db.execute(delete(AuthSession).where(AuthSession.expires_at <= now()))
    token = secrets.token_urlsafe(32)
    db.add(AuthSession(token_hash=digest(token), user_id=user.id, expires_at=now() + timedelta(seconds=MAX_AGE)))
    guest = request.cookies.get('on_derma_gemma_guest')
    owner = guest_owner or (digest(guest) if guest else None)
    if owner:
        db.execute(update(Consultation).where(Consultation.owner == owner, Consultation.expires_at > now()).values(owner=digest('member:' + user.id)))
    response.set_cookie(COOKIE, token, max_age=MAX_AGE, httponly=True, secure=settings.secure_cookies or request.url.scheme == 'https', samesite='lax')
    response.delete_cookie('on_derma_gemma_guest')
    return auth_result(db, user)


def router(factory):
    routes = APIRouter(prefix='/api/auth')
    # Use a real hash for unknown accounts to keep password checks comparable.
    unknown_hash = hash_password(secrets.token_urlsafe(32))

    @routes.get('/me')
    def me(request: Request):
        with factory() as db:
            user = current_user(db, request)
            return auth_result(db, user)

    @routes.patch('/me')
    def update_nickname(payload: NicknameUpdate, request: Request):
        with factory.begin() as db:
            user = current_user(db, request)
            if not user:
                raise HTTPException(401, '로그인 후 닉네임을 변경해 주세요.')
            user.name = payload.name
            db.flush()
            return auth_result(db, user)

    @routes.post('/register', status_code=201)
    def register(payload: Registration, request: Request, response: Response):
        if not settings.email_auth_enabled:
            raise HTTPException(403, '이메일 회원가입 및 비밀번호 로그인은 보안상 비활성화되었습니다. 카카오 또는 Google 간편 로그인을 이용해 주세요.')
        try:
            with factory.begin() as db:
                if db.scalar(select(User).where(User.email == payload.email)):
                    raise HTTPException(409, '이미 가입한 이메일입니다. 로그인해 주세요.')
                user = User(id=str(uuid.uuid4()), email=payload.email, name=payload.name, password_hash=hash_password(payload.password))
                db.add(user)
                db.flush()
                return sign_in(db, user, request, response)
        except IntegrityError:
            raise HTTPException(409, '이미 가입한 이메일입니다. 로그인해 주세요.')

    @routes.post('/login')
    def login(payload: Credentials, request: Request, response: Response):
        if not settings.email_auth_enabled:
            raise HTTPException(403, '이메일 회원가입 및 비밀번호 로그인은 보안상 비활성화되었습니다. 카카오 또는 Google 간편 로그인을 이용해 주세요.')
        with factory.begin() as db:
            user = db.scalar(select(User).where(User.email == payload.email))
            stored = user.password_hash if user and user.password_hash else unknown_hash
            calculated = hash_password(payload.password, stored.split(':')[0])
            if not secrets.compare_digest(calculated, stored) or not user or not user.password_hash:
                raise HTTPException(401, '이메일 또는 비밀번호가 맞지 않습니다.')
            return sign_in(db, user, request, response)

    @routes.post('/logout')
    def logout(request: Request, response: Response):
        token = request.cookies.get(COOKIE)
        with factory.begin() as db:
            if token:
                db.execute(delete(AuthSession).where(AuthSession.token_hash == digest(token)))
        response.delete_cookie(COOKIE)
        response.delete_cookie('on_derma_gemma_guest')
        return {'user': None}

    @routes.delete('/me')
    def delete_account(request: Request, response: Response):
        with factory.begin() as db:
            user = current_user(db, request)
            if not user:
                raise HTTPException(401, '로그인 상태에서만 회원탈퇴를 진행할 수 있습니다.')
            owner_hash = digest('member:' + user.id)
            session_ids = list(db.scalars(select(Consultation.id).where(Consultation.owner == owner_hash)))
            if session_ids:
                db.execute(delete(Message).where(Message.session_id.in_(session_ids)))
                db.execute(delete(Analysis).where(Analysis.session_id.in_(session_ids)))
                db.execute(delete(Consultation).where(Consultation.id.in_(session_ids)))
            db.execute(delete(AuthSession).where(AuthSession.user_id == user.id))
            db.execute(delete(SocialIdentity).where(SocialIdentity.user_id == user.id))
            db.execute(delete(User).where(User.id == user.id))
        response.delete_cookie(COOKIE)
        response.delete_cookie('on_derma_gemma_guest')
        return {'deleted': True, 'user': None}

    return routes
