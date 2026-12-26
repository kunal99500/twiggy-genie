from datetime import UTC, datetime, timedelta
from hashlib import sha256
from secrets import token_urlsafe

from fastapi import Request, Response
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.database import settings
from app.models import BrowserSession, User
from app.security import issue_access_token


COOKIE = "twiggy_remember"
LIFETIME = timedelta(days=30)
PATH = "/api/auth"


def digest(value: str) -> str:
    return sha256(value.encode()).hexdigest()


def forget_browser(db: Session, request: Request, response: Response):
    secret = request.cookies.get(COOKIE)
    if secret:
        db.execute(delete(BrowserSession).where(BrowserSession.secret_hash == digest(secret)))
        response.delete_cookie(COOKIE, path=PATH, httponly=True, samesite="strict")


def sign_in(db: Session, user: User, request: Request, response: Response, remember: bool) -> str:
    forget_browser(db, request, response)
    session_id = None
    if remember:
        now = datetime.now(UTC)
        db.execute(delete(BrowserSession).where(
            BrowserSession.user_id == user.id, BrowserSession.expires_at <= now
        ))
        secret = token_urlsafe(32)
        session = BrowserSession(
            user_id=user.id, secret_hash=digest(secret), expires_at=now + LIFETIME
        )
        db.add(session)
        db.flush()
        session_id = session.id
        local = request.url.hostname in ("localhost", "127.0.0.1", "::1")
        response.set_cookie(
            COOKIE, secret, path=PATH, max_age=int(LIFETIME.total_seconds()),
            httponly=True, samesite="strict", secure=settings.secure_cookies and not local,
        )
    token = issue_access_token(user.id, user.auth_version, session_id)
    db.commit()
    return token


def resume(db: Session, request: Request, response: Response):
    secret = request.cookies.get(COOKIE)
    if not secret:
        return {"access_token": None}
    row = db.execute(
        select(User, BrowserSession).join(BrowserSession).where(
            BrowserSession.secret_hash == digest(secret),
            BrowserSession.expires_at > datetime.now(UTC),
        )
    ).one_or_none()
    if not row:
        forget_browser(db, request, response)
        db.commit()
        return {"access_token": None}
    user, session = row
    return {"access_token": issue_access_token(user.id, user.auth_version, session.id)}
