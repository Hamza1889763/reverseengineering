from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..models import Project, User
from ..services import auth

router = APIRouter(prefix="/api/auth", tags=["auth"])
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class RegisterBody(BaseModel):
    email: str = Field(max_length=320)
    name: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=10, max_length=256)


class LoginBody(BaseModel):
    email: str = Field(max_length=320)
    password: str = Field(max_length=256)


def user_out(u: User) -> dict:
    return {"id": str(u.id), "email": u.email, "name": u.name, "role": u.role}


def _set_cookie(resp: Response, user: User) -> None:
    s = get_settings()
    resp.set_cookie(auth.COOKIE, auth.issue_token(user), max_age=s.session_hours * 3600, httponly=True,
                    secure=s.cookie_secure, samesite="strict", path="/")


@router.post("/register", status_code=201)
def register(body: RegisterBody, resp: Response, db: Session = Depends(get_db)):
    if not get_settings().allow_registration:
        raise HTTPException(403, "Registration is disabled")
    email = body.email.strip().lower()
    if not EMAIL_RE.match(email):
        raise HTTPException(422, "Enter a valid email address")
    if body.password.lower() == email or len(set(body.password)) < 4:
        raise HTTPException(422, "Choose a stronger password")
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(409, "An account with this email already exists")
    # first account on a fresh install becomes admin
    role = "admin" if db.scalar(select(func.count(User.id))) == 0 else "user"
    user = User(email=email, name=body.name.strip(), password_hash=auth.hash_password(body.password), role=role,
                last_login_at=datetime.now(timezone.utc))
    db.add(user)
    db.flush()
    if role == "admin":  # adopt projects created before accounts existed
        db.execute(update(Project).where(Project.owner_id.is_(None)).values(owner_id=user.id))
    db.commit()
    _set_cookie(resp, user)
    return user_out(user)


@router.post("/login")
def login(body: LoginBody, resp: Response, db: Session = Depends(get_db)):
    s = get_settings()
    email = body.email.strip().lower()
    user = db.scalar(select(User).where(User.email == email))
    now = datetime.now(timezone.utc)
    if not user:
        auth.dummy_verify(body.password)
        raise HTTPException(401, "Wrong email or password")
    if user.locked_until and user.locked_until > now:
        mins = int((user.locked_until - now).total_seconds() // 60) + 1
        raise HTTPException(429, f"Too many failed attempts. Try again in {mins} minute(s).")
    if not auth.verify_password(user.password_hash, body.password) or not user.is_active:
        user.failed_logins += 1
        if user.failed_logins >= s.max_failed_logins:
            user.locked_until = now + timedelta(minutes=s.lockout_minutes)
            user.failed_logins = 0
        db.commit()
        raise HTTPException(401, "Wrong email or password")
    user.failed_logins, user.locked_until, user.last_login_at = 0, None, now
    db.commit()
    _set_cookie(resp, user)
    return user_out(user)


@router.post("/logout", status_code=204)
def logout(resp: Response):
    resp.delete_cookie(auth.COOKIE, path="/")


@router.post("/logout-all", status_code=204)
def logout_all(resp: Response, user: User = Depends(auth.current_user), db: Session = Depends(get_db)):
    """Invalidate every session of this user on every device."""
    user.token_version += 1
    db.commit()
    resp.delete_cookie(auth.COOKIE, path="/")


@router.get("/me")
def me(user: User = Depends(auth.current_user)):
    return user_out(user)


class PasswordBody(BaseModel):
    current_password: str = Field(max_length=256)
    new_password: str = Field(min_length=10, max_length=256)


@router.post("/password")
def change_password(body: PasswordBody, resp: Response, user: User = Depends(auth.current_user),
                    db: Session = Depends(get_db)):
    if not auth.verify_password(user.password_hash, body.current_password):
        raise HTTPException(400, "Current password is wrong")
    user.password_hash = auth.hash_password(body.new_password)
    user.token_version += 1  # sign out other devices
    db.commit()
    _set_cookie(resp, user)
    return {"ok": True}
