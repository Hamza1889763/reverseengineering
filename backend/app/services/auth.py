"""Password hashing (argon2id) and signed session tokens (JWT in an HttpOnly cookie)."""
from __future__ import annotations

import logging
import secrets
import uuid
from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..models import User

log = logging.getLogger(__name__)
_hasher = PasswordHasher()
COOKIE = "re_session"
ALG = "HS256"
_ephemeral_secret: str | None = None


def secret_key() -> str:
    global _ephemeral_secret
    key = get_settings().secret_key
    if key:
        return key
    if _ephemeral_secret is None:
        _ephemeral_secret = secrets.token_urlsafe(48)
        log.warning("SECRET_KEY is not set: using a random key, so everyone is logged out on restart. "
                    "Set SECRET_KEY in .env for any real deployment.")
    return _ephemeral_secret


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, InvalidHashError):
        return False


# Constant-time-ish dummy check so unknown emails take as long as wrong passwords.
_DUMMY_HASH = _hasher.hash(secrets.token_hex(16))


def dummy_verify(password: str) -> None:
    verify_password(_DUMMY_HASH, password)


def issue_token(user: User) -> str:
    now = datetime.now(timezone.utc)
    payload = {"sub": str(user.id), "tv": user.token_version, "iat": now,
               "exp": now + timedelta(hours=get_settings().session_hours)}
    return jwt.encode(payload, secret_key(), algorithm=ALG)


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    token = request.cookies.get(COOKIE)
    if not token:
        raise HTTPException(401, "Not signed in")
    try:
        payload = jwt.decode(token, secret_key(), algorithms=[ALG])
        user = db.get(User, uuid.UUID(payload["sub"]))
    except (jwt.PyJWTError, KeyError, ValueError):
        raise HTTPException(401, "Session expired, please sign in again") from None
    if not user or not user.is_active or payload.get("tv") != user.token_version:
        raise HTTPException(401, "Session expired, please sign in again")
    return user
