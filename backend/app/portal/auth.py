"""Backend-only credentials and revocable, opaque browser sessions."""
from hashlib import scrypt, sha256
from hmac import compare_digest
from secrets import token_urlsafe
from threading import Lock
from time import monotonic
from typing import Annotated, Literal
import os

from fastapi import Cookie, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import text

COOKIE = "dz_session"
ROLES = {"analyst": "Analyst", "admin": "Administrator"}
_attempts = {}
_lock = Lock()


class Principal(BaseModel):
    username: Literal["analyst", "admin"]
    role: Literal["analyst", "admin"]
    name: str


class Credentials(BaseModel):
    username: str = Field(min_length=1, max_length=32)
    password: str = Field(min_length=1, max_length=256, repr=False)


def principal(username):
    return Principal(username=username, role=username, name=ROLES[username])


def origin(request):
    value = request.headers.get("origin")
    if value and value not in request.app.state.settings.cors_origins and value != str(request.base_url).rstrip("/"):
        raise HTTPException(403, "Request origin is not authorized.")


def authenticate(request, credentials):
    key = request.client.host if request.client else "unknown"
    now = monotonic()
    with _lock:
        for old in [k for k, (_, since) in _attempts.items() if now - since >= 60]:
            _attempts.pop(old, None)
        count, since = _attempts.get(key, (0, now))
        if count >= 12 or len(_attempts) >= 1024 and key not in _attempts:
            raise HTTPException(429, "Too many login attempts. Try again in one minute.")
        _attempts[key] = count + 1, since
    supplied = credentials.username.lower()
    password_setting = {
        "analyst": request.app.state.settings.demo_analyst_password,
        "admin": request.app.state.settings.demo_admin_password,
    }.get(supplied)
    configured = password_setting.get_secret_value() if password_setting else ""
    salt = b"DZ-Investigate demo credential comparison"
    def digest(value):
        return scrypt(value.encode(), salt=salt, n=16384, r=8, p=1)
    if not compare_digest(digest(credentials.password), digest(configured)) or len(configured) < 12:
        raise HTTPException(401, "Invalid username or password.")
    with _lock:
        _attempts.pop(key, None)
    return principal(supplied)


def digest_token(token):
    return sha256(token.encode()).hexdigest()


def create_session(connection, user):
    token = token_urlsafe(32)
    connection.execute(text("DELETE FROM portal.sessions WHERE expires_at <= now()"))
    connection.execute(text("""
        INSERT INTO portal.sessions VALUES (:digest,:principal,now()+interval '8 hours')
    """), {"digest": digest_token(token), "principal": user.username})
    return token


def current_user(request: Request, session: Annotated[str | None, Cookie(alias=COOKIE)] = None) -> Principal:
    from app.portal.storage import database
    if not session or len(session) != 43:
        raise HTTPException(401, "Sign in to continue.")
    with database(request) as connection:
        name = connection.execute(text("""
            SELECT principal FROM portal.sessions WHERE digest=:digest AND expires_at>now()
        """), {"digest": digest_token(session)}).scalar()
    if name not in ROLES:
        raise HTTPException(401, "Your session has expired.")
    return principal(name)
