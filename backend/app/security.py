from datetime import UTC, datetime, timedelta
from typing import Annotated
from uuid import UUID

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.database import get_db, settings
from app.models import BrowserSession, User


bearer = HTTPBearer(auto_error=False)
ISSUER = "twiggy-genie"
AUDIENCE = "twiggy-api"


def issue_access_token(user_id: UUID, version: int = 0, session_id: UUID | None = None) -> str:
    now = datetime.now(UTC)
    claims = {
        "sub": str(user_id),
        "version": version,
        "iss": ISSUER,
        "aud": AUDIENCE,
        "iat": now,
        "exp": now + timedelta(hours=1),
    }
    if session_id:
        claims["sid"] = str(session_id)
    return jwt.encode(claims, settings.jwt_secret.get_secret_value(), algorithm="HS256")


def authenticated_user(db: Session, token: str, *, with_profile: bool = False) -> User | None:
    try:
        claims = jwt.decode(
            token,
            settings.jwt_secret.get_secret_value(),
            algorithms=["HS256"],
            issuer=ISSUER,
            audience=AUDIENCE,
            options={"require": ["sub", "iat", "exp"]},
        )
        user_id = UUID(claims["sub"])
        session_id = UUID(claims["sid"]) if "sid" in claims else None
    except (jwt.InvalidTokenError, ValueError, TypeError):
        return None

    stmt = select(User).where(User.id == user_id, User.auth_version == claims.get("version", 0))
    if session_id:
        stmt = stmt.join(BrowserSession).where(
            BrowserSession.id == session_id, BrowserSession.expires_at > datetime.now(UTC)
        )
    if with_profile:
        stmt = stmt.options(joinedload(User.profile))
    return db.scalar(stmt)


def get_genie_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    db: Annotated[Session, Depends(get_db)],
) -> User:
    return require_user(db, credentials, with_profile=True)


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    db: Annotated[Session, Depends(get_db)],
) -> User:
    return require_user(db, credentials)


def require_user(db: Session, credentials: HTTPAuthorizationCredentials | None, *, with_profile=False):
    user = authenticated_user(db, credentials.credentials, with_profile=with_profile) if credentials else None
    if not user:
        raise HTTPException(
            401, "Authentication required", headers={"WWW-Authenticate": "Bearer"}
        )
    return user
