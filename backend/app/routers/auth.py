from datetime import UTC, datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, EmailStr, SecretStr
from sqlalchemy.exc import IntegrityError
from sqlalchemy import select, update

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pwdlib import PasswordHash
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Cart, GroupOrder, Restaurant, User, UserProfile
from app.schemas import ProfileInput, SignupRequest, SignupResponse
from app.services.cart import validate_dish
from app.schemas import AccountResponse, LoginRequest, TokenResponse
from app.security import get_current_user
from app.services.sessions import sign_in, resume, forget_browser


router = APIRouter(prefix="/api/auth", tags=["Auth"])
password_hasher = PasswordHash.recommended()
dummy_hash = password_hasher.hash("unused dummy credential")


@router.post("/signup", status_code=201, response_model=SignupResponse)
def signup(data: SignupRequest, db: Annotated[Session, Depends(get_db)]):
    email = data.email.lower()
    password = data.password.get_secret_value()

    if not 8 <= len(password) <= 128:
        raise HTTPException(422, "Use a password between 8 and 128 characters")

    statement = (
        insert(User)
        .values(email=email, password_hash=password_hasher.hash(password))
        .on_conflict_do_nothing(index_elements=[User.email])
        .returning(User.id)
    )

    with db.begin():
        user_id = db.scalar(statement)

        if user_id is None:
            raise HTTPException(409, "Email already registered")

        db.add(UserProfile(user_id=user_id, **data.profile.model_dump()))

    return SignupResponse(id=user_id, email=email)


@router.post("/login", response_model=TokenResponse)
def login(data: LoginRequest, request: Request, response: Response, db: Annotated[Session, Depends(get_db)]):
    password = data.password.get_secret_value()
    if len(password) > 128:
        raise HTTPException(401, "Invalid email or password")

    user = db.scalar(select(User).where(User.email == data.email.lower()))
    stored_hash = user.password_hash if user is not None else dummy_hash
    matches = password_hasher.verify(password, stored_hash)

    if user is None or not matches:
        raise HTTPException(401, "Invalid email or password")

    response.headers["Cache-Control"] = "no-store"
    return TokenResponse(access_token=sign_in(db, user, request, response, data.remember))


@router.post("/session")
def restore_session(request: Request, response: Response, db: Annotated[Session, Depends(get_db)]):
    response.headers["Cache-Control"] = "no-store"
    return resume(db, request, response)


@router.post("/logout")
def logout(request: Request, response: Response, db: Annotated[Session, Depends(get_db)]):
    forget_browser(db, request, response)
    db.commit()
    return {"signed_out": True}


@router.get("/me", response_model=AccountResponse)
def me(user: Annotated[User, Depends(get_current_user)]):
    return AccountResponse(id=user.id, email=user.email)


class SettingsProfile(ProfileInput):
    # The delivery map owns coordinates. Profile edits only accept address text.
    latitude: None = None
    longitude: None = None


class SettingsResponse(BaseModel):
    email: EmailStr | None
    profile: SettingsProfile


class SettingsUpdate(SettingsResponse):
    model_config = ConfigDict(extra="forbid")

    current_password: SecretStr | None = None
    new_password: SecretStr | None = None


def settings_response(user: User, profile: UserProfile) -> SettingsResponse:
    return SettingsResponse(
        email=user.email,
        profile=SettingsProfile(
            city=profile.city,
            address=profile.address,
            diet=profile.diet,
            allergens=profile.allergens,
            budget=profile.default_budget,
        ),
    )


@router.get("/profile", response_model=SettingsResponse)
def read_settings(
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    profile = db.get(UserProfile, user.id)
    if profile is None:
        raise HTTPException(409, "A profile is required")
    return settings_response(user, profile)


@router.put("/profile", response_model=SettingsResponse)
def save_settings(
    data: SettingsUpdate,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    # Use the same lock as cart edits, group contributions and checkout.
    db.scalar(select(User.id).where(User.id == user.id).with_for_update())
    db.refresh(user)
    profile = db.get(UserProfile, user.id)
    if profile is None:
        raise HTTPException(409, "A profile is required")

    email = data.email.lower() if data.email else None
    new_hash = None
    if email != user.email or data.new_password is not None:
        if not user.password_hash or not email:
            raise HTTPException(403, "Sign-in details require a registered account")
        password = data.current_password.get_secret_value() if data.current_password else ""
        if len(password) > 128 or not password_hasher.verify(password, user.password_hash):
            raise HTTPException(403, "Check your current password.")
        if data.new_password is not None:
            new_password = data.new_password.get_secret_value()
            if not 8 <= len(new_password) <= 128:
                raise HTTPException(422, "Use a password between 8 and 128 characters")
            new_hash = password_hasher.hash(new_password)

    changes = data.profile
    if not db.scalar(select(Restaurant.id).where(Restaurant.city == changes.city).limit(1)):
        raise HTTPException(422, "Choose a supported delivery city.")
    city_changed = profile.city != changes.city
    if city_changed or profile.address != changes.address:
        profile.latitude = profile.longitude = None
    profile.city = changes.city
    profile.address = changes.address
    profile.diet = changes.diet
    profile.allergens = changes.allergens
    profile.default_budget = changes.default_budget

    try:
        cart = db.scalar(select(Cart).where(Cart.user_id == user.id))
        if cart:
            for item in cart.items:
                try:
                    validate_dish(profile, item.dish)
                except HTTPException as exc:
                    raise HTTPException(
                        409, f"Remove {item.dish.name} from your cart before saving. {exc.detail}"
                    ) from exc
        if city_changed:
            db.execute(update(GroupOrder).where(
                GroupOrder.owner_id == user.id, GroupOrder.closed_at.is_(None),
            ).values(closed_at=datetime.now(UTC)))
        if email != user.email or new_hash:
            user.recovery_hash = None
            user.reset_hash = None
            user.reset_expires = None
        user.email = email
        if new_hash:
            user.password_hash = new_hash
        response = settings_response(user, profile)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Email already registered") from None
    return response
