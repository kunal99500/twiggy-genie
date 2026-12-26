from datetime import UTC, datetime, timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, aliased, joinedload
from sse_starlette.sse import EventSourceResponse

from app.database import get_db
from app.models import Cart, CartItem, Dish, GroupOrder, User, UserProfile
from app.schemas import CartAddRequest, CartResponse, CatalogFilters
from app.security import get_current_user
from app.services.cart import add_cart_line, summarize_cart
from app.services.mcp_catalog import search_catalog
from app.services.group_events import group_events


router = APIRouter(prefix="/api/groups", tags=["Group orders"])
DB = Annotated[Session, Depends(get_db)]
CurrentUser = Annotated[User, Depends(get_current_user)]


class Contribution(BaseModel):
    model_config = ConfigDict(extra="forbid")
    dish_id: str = Field(min_length=1, max_length=20)
    quantity: int = Field(default=1, ge=1, le=10)


def active_invite(db: Session, group_id: UUID, *, lock: bool = False) -> GroupOrder:
    group = db.get(GroupOrder, group_id)
    if group is None:
        raise HTTPException(404, "Invitation unavailable")
    if lock:
        # Serialize with checkout, cart edits and revocation before rechecking the link.
        db.scalar(select(User.id).where(User.id == group.owner_id).with_for_update())
        db.refresh(group)
    if group.closed_at or group.expires_at <= datetime.now(UTC):
        raise HTTPException(410, "This group order has ended.")
    return group


def profiles(db: Session, owner_id: UUID, guest_id: UUID):
    rows = db.scalars(select(UserProfile).where(UserProfile.user_id.in_([owner_id, guest_id])))
    by_id = {profile.user_id: profile for profile in rows}
    owner = by_id.get(owner_id)
    guest = by_id.get(guest_id)
    if not owner or not guest:
        raise HTTPException(409, "Complete your profile to join.")
    if guest.city.casefold() != owner.city.casefold():
        raise HTTPException(409, "Choose the host’s delivery city to join.")
    return owner, guest


def shared_summary(cart: CartResponse):
    return {
        "version": cart.cart_version,
        "total": cart.cart_total,
        "pricing": cart.pricing,
        "items": [
            {
                "name": line.dish_name, "quantity": line.quantity, "price": line.line_total,
                "contributor": line.guest_label or "Host",
                "unit_price": line.unit_price, "restaurant": line.restaurant_name,
                "selected_spice_level": line.selected_spice_level,
                "removed_ingredients": line.removed_ingredients,
            }
            for line in cart.items
        ],
    }


def open_invite(db: Session, owner_id: UUID) -> GroupOrder | None:
    return db.scalar(select(GroupOrder).where(
        GroupOrder.owner_id == owner_id,
        GroupOrder.closed_at.is_(None),
        GroupOrder.expires_at > datetime.now(UTC),
    ))


@router.get("/current")
def current_invite(user: CurrentUser, db: DB):
    group = open_invite(db, user.id)
    return {"invite": {"id": group.id, "expires_at": group.expires_at} if group else None}


@router.post("")
def invite(user: CurrentUser, db: DB):
    db.scalar(select(User.id).where(User.id == user.id).with_for_update())
    now = datetime.now(UTC)
    group = open_invite(db, user.id)
    if group is None:
        group = GroupOrder(owner_id=user.id, expires_at=now + timedelta(hours=2))
        db.add(group)
        db.flush()
    result = {"id": group.id, "expires_at": group.expires_at}
    db.commit()
    return result


@router.get("/{group_id}")
def status(group_id: UUID, user: CurrentUser, db: DB):
    guest = aliased(UserProfile)
    stmt = (
        select(GroupOrder, UserProfile, guest.city, Cart)
        .join(UserProfile, UserProfile.user_id == GroupOrder.owner_id)
        .join(guest, guest.user_id == user.id)
        .outerjoin(Cart, Cart.user_id == GroupOrder.owner_id)
        .where(GroupOrder.id == group_id)
        .options(joinedload(Cart.items).joinedload(CartItem.dish).joinedload(Dish.restaurant))
    )
    row = db.execute(stmt).unique().one_or_none()
    if row is None:
        raise HTTPException(404, "Invitation unavailable")
    group, owner, guest_city, cart = row
    if group.closed_at or group.expires_at <= datetime.now(UTC):
        raise HTTPException(410, "This group order has ended.")
    if guest_city.casefold() != owner.city.casefold():
        raise HTTPException(409, "Choose the host’s delivery city to join.")
    summary = summarize_cart(db, owner, cart)
    if user.id == group.owner_id:
        return {**shared_summary(summary), "host": True, "cart": summary}
    return {**shared_summary(summary), "host": False}


@router.get("/{group_id}/events")
def updates(group_id: UUID, user: CurrentUser, db: DB):
    group = active_invite(db, group_id)
    profiles(db, group.owner_id, user.id)
    owner_id = group.owner_id
    db.close()
    # Only a refresh signal is streamed. Each snapshot checks access and expiry again.
    return EventSourceResponse(group_events(owner_id))


@router.get("/{group_id}/menu")
def menu(group_id: UUID, user: CurrentUser, db: DB, q: str = Query("", max_length=80)):
    group = active_invite(db, group_id)
    owner, guest = profiles(db, group.owner_id, user.id)
    diets = {owner.diet, guest.diet}
    filters = CatalogFilters(
        dish_name=q.strip() or None,
        veg_type="veg" if diets.intersection({"veg", "jain"}) else None,
        jain_only="jain" in diets,
        allergens=guest.allergens,
        limit=100,
    )
    matches = search_catalog(db, owner.user_id, filters).matches
    result = []
    for match in matches:
        dish = match.dish
        if "eggetarian" in diets and dish.veg_type == "nonveg":
            continue
        result.append({
            "id": dish.id, "name": dish.name, "price": dish.price,
            "restaurant": match.restaurant.name, "diet": dish.veg_type,
            "allergens": dish.allergens, "spice": dish.spice_level,
        })
        if len(result) == 24:
            break
    return result


@router.post("/{group_id}/items")
def contribute(group_id: UUID, data: Contribution, user: CurrentUser, db: DB):
    group = active_invite(db, group_id, lock=True)
    owner, guest = profiles(db, group.owner_id, user.id)
    # active_invite already locked the owner. Reuse the validated cart snapshot.
    _, summary = add_cart_line(db, owner, CartAddRequest(
        dish_id=data.dish_id, quantity=data.quantity,
    ), guest=guest)
    result = shared_summary(summary)
    db.commit()
    return result


@router.delete("/{group_id}")
def close(group_id: UUID, user: CurrentUser, db: DB):
    group = active_invite(db, group_id, lock=True)
    if group.owner_id != user.id:
        raise HTTPException(403, "Only the host can close the group.")
    group.closed_at = datetime.now(UTC)
    db.commit()
    return {"closed": True}
