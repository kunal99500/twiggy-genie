from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Cart, GroupOrder, SavedAddress, User, UserProfile
from app.security import get_current_user


router = APIRouter(prefix="/api/addresses", tags=["Saved addresses"])
DB = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]


class Label(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    label: str = Field(min_length=1, max_length=40)


def lock_profile(db: Session, user: User):
    db.scalar(select(User.id).where(User.id == user.id).with_for_update())
    profile = db.get(UserProfile, user.id)
    if profile is None:
        raise HTTPException(409, "A profile is required.")
    return profile


def owned_address(db: Session, user: User, address_id: UUID):
    address = db.scalar(select(SavedAddress).where(
        SavedAddress.id == address_id, SavedAddress.user_id == user.id,
    ))
    if not address:
        raise HTTPException(404, "Address not found.")
    return address


def address_data(address: SavedAddress, profile: UserProfile):
    return {
        "id": address.id, "label": address.label, "city": address.city,
        "address": address.address, "pinned": address.latitude is not None,
        "active": (address.city, address.address, address.latitude, address.longitude) ==
                  (profile.city, profile.address, profile.latitude, profile.longitude),
    }


@router.get("")
def list_addresses(user: CurrentUser, db: DB):
    profile = db.get(UserProfile, user.id)
    if not profile:
        raise HTTPException(409, "A profile is required.")
    rows = db.scalars(select(SavedAddress).where(
        SavedAddress.user_id == user.id
    ).order_by(SavedAddress.created_at.desc()))
    return [address_data(row, profile) for row in rows]


@router.post("", status_code=201)
def save_current(data: Label, user: CurrentUser, db: DB):
    profile = lock_profile(db, user)
    if not profile.address:
        raise HTTPException(409, "Set a delivery address first.")
    saved = db.scalars(select(SavedAddress).where(SavedAddress.user_id == user.id)).all()
    if any(row.label.casefold() == data.label.casefold() for row in saved):
        raise HTTPException(409, "Choose a different address label.")
    if len(saved) >= 20:
        raise HTTPException(409, "Remove an address before saving another.")
    address = SavedAddress(
        user_id=user.id, label=data.label, city=profile.city, address=profile.address,
        latitude=profile.latitude, longitude=profile.longitude,
    )
    db.add(address)
    db.flush()
    result = address_data(address, profile)
    db.commit()
    return result


@router.post("/{address_id}/use")
def use_address(address_id: UUID, user: CurrentUser, db: DB):
    profile = lock_profile(db, user)
    address = owned_address(db, user, address_id)
    if address.city != profile.city:
        cart = db.scalar(select(Cart).where(Cart.user_id == user.id))
        if cart and cart.items:
            raise HTTPException(409, "Remove items from your cart before switching cities.")
        db.execute(update(GroupOrder).where(
            GroupOrder.owner_id == user.id, GroupOrder.closed_at.is_(None),
        ).values(closed_at=datetime.now(UTC)))
    profile.city = address.city
    profile.address = address.address
    profile.latitude = address.latitude
    profile.longitude = address.longitude
    db.commit()
    return {"selected": True}


@router.delete("/{address_id}")
def remove_address(address_id: UUID, user: CurrentUser, db: DB):
    lock_profile(db, user)
    db.delete(owned_address(db, user, address_id))
    db.commit()
    return {"removed": True}
