from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
import logging
from secrets import compare_digest, token_urlsafe
import smtplib
import ssl
from typing import Annotated

import httpx
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Response
from pydantic import BaseModel, EmailStr, SecretStr
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.database import engine, get_db, settings
from app.models import BrowserSession, User
from app.routers.auth import password_hasher
from app.security import get_current_user
from app.services.sessions import digest


router = APIRouter(prefix="/api/auth/recovery", tags=["Password recovery"])
DB = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]
EMAIL_LIFETIME = timedelta(minutes=15)


class EmailRequest(BaseModel):
    email: EmailStr


class ResetRequest(EmailRequest):
    code: SecretStr
    new_password: SecretStr


class CodeRequest(BaseModel):
    current_password: SecretStr


def brevo_enabled() -> bool:
    return bool(
        settings.brevo_sender
        and settings.brevo_api_key
        and settings.brevo_api_key.get_secret_value().strip()
    )


def email_enabled() -> bool:
    return brevo_enabled() or bool(settings.smtp_host and settings.smtp_from)


@router.get("/options")
def options():
    return {"email_enabled": email_enabled()}


@router.post("/code")
def create_code(data: CodeRequest, user: CurrentUser, db: DB, response: Response):
    db.scalar(select(User.id).where(User.id == user.id).with_for_update())
    db.refresh(user)
    password = data.current_password.get_secret_value()
    if not user.password_hash or len(password) > 128 or not password_hasher.verify(password, user.password_hash):
        raise HTTPException(403, "Check your current password.")
    code = token_urlsafe(24)
    user.recovery_hash = digest(code)
    db.commit()
    response.headers["Cache-Control"] = "no-store"
    return {"code": code}


def send_code(address: str, code: str):
    subject = "Your Twiggy Genie password reset code"
    body = (
        "Enter this code in Twiggy Genie to reset your password. It expires in 15 minutes.\n\n"
        f"{code}\n\nIf you did not request this, ignore this email."
    )
    try:
        if brevo_enabled():
            response = httpx.post(
                "https://api.brevo.com/v3/smtp/email",
                headers={"api-key": settings.brevo_api_key.get_secret_value()},
                json={
                    "sender": {"name": "Twiggy Genie", "email": settings.brevo_sender},
                    "to": [{"email": address}],
                    "subject": subject,
                    "textContent": body,
                },
                timeout=10,
            )
            response.raise_for_status()
            return

        message = EmailMessage()
        message["From"] = settings.smtp_from
        message["To"] = address
        message["Subject"] = subject
        message.set_content(body)
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as client:
            client.starttls(context=ssl.create_default_context())
            if settings.smtp_user and settings.smtp_password:
                client.login(settings.smtp_user, settings.smtp_password.get_secret_value())
            client.send_message(message)
    except (httpx.HTTPError, OSError, smtplib.SMTPException):
        logging.getLogger(__name__).error("Password reset email delivery failed")
        # Allow a retry after failure without clearing a newer request.
        with engine.begin() as connection:
            connection.execute(
                update(User)
                .where(User.email == address, User.reset_hash == digest(code))
                .values(reset_hash=None, reset_expires=None)
            )


@router.post("/email")
def request_email(data: EmailRequest, db: DB, tasks: BackgroundTasks):
    if not email_enabled():
        raise HTTPException(503, "Email recovery is unavailable. Use your saved recovery code.")
    user = db.scalar(select(User).where(User.email == data.email.lower()).with_for_update())
    now = datetime.now(UTC)
    if user and (not user.reset_expires or user.reset_expires <= now + EMAIL_LIFETIME - timedelta(minutes=1)):
        code = token_urlsafe(24)
        user.reset_hash = digest(code)
        user.reset_expires = now + EMAIL_LIFETIME
        db.commit()
        tasks.add_task(send_code, data.email.lower(), code)
    return {"message": "If this account exists, a reset code will be sent to its email."}


@router.post("/reset")
def reset_password(data: ResetRequest, db: DB):
    user = db.scalar(select(User).where(User.email == data.email.lower()).with_for_update())
    code = digest(data.code.get_secret_value().strip())
    if not user or not (
        compare_digest(code, user.recovery_hash or "") or
        (user.reset_expires and user.reset_expires > datetime.now(UTC)
         and compare_digest(code, user.reset_hash or ""))
    ):
        raise HTTPException(400, "The recovery code is invalid or expired.")
    password = data.new_password.get_secret_value()
    if not 8 <= len(password) <= 128:
        raise HTTPException(422, "Use a password between 8 and 128 characters.")
    user.password_hash = password_hasher.hash(password)
    user.auth_version += 1
    user.recovery_hash = user.reset_hash = user.reset_expires = None
    db.execute(delete(BrowserSession).where(BrowserSession.user_id == user.id))
    db.commit()
    return {"reset": True}
