import json

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models import User, UserProfile, Cart, OrderConfirmation
from app.schemas import CartResponse, OrderPreviewResponse, OrderRestrictions
from app.services.cart import validate_dish, load_cart, summarize_cart
from app.services.delivery import estimate_delivery, delivery_location, route_metrics
from app.models import GroupOrder, Order, OrderItem

from app.schemas import (
    PlaceOrderRequest,
    PlaceOrderResponse,
    CANCELLATION_WINDOW_SECONDS
)

ADDRESS_REQUIRED = (
    "Save a delivery address before placing your order. "
    "Enter your address and select Save address, or choose one from Saved addresses."
)


@dataclass
class CheckoutState:
    cart: Cart
    profile: UserProfile
    summary: CartResponse
    latitude: float
    longitude: float
    eta_minutes: int
    snapshot_hash: str

def estimate_order_eta(cart: Cart, latitude: float, longitude: float):

    _, travel = route_metrics(cart.items, latitude, longitude)

    return max(
        item.dish.prep_minutes for item in cart.items
    ) + travel



def checkout_state(
    db: Session,
    user_id: UUID,
    max_total: int | None,
    restrictions: OrderRestrictions | None = None,
) -> CheckoutState:

    db.scalar(
        select(User).where(User.id == user_id).with_for_update()
    )

    profile = db.get(UserProfile, user_id)

    if profile is None:
        raise HTTPException(409, "A profile is required")

    if not profile.address or not profile.address.strip():
        raise HTTPException(409, ADDRESS_REQUIRED)

    cart = load_cart(db, user_id)

    if cart is None or not cart.items:
        raise HTTPException(409, "Cart is empty")

    for item in cart.items:
        validate_dish(profile, item.dish, restrictions)

    latitude, longitude = delivery_location(db, profile)
    summary = summarize_cart(db, profile, cart, location=(latitude, longitude))

    if max_total is not None and summary.cart_total > max_total:
        raise HTTPException(409, "Cart exceeds the requested budget")

    eta = estimate_order_eta(cart, latitude, longitude)

    snapshot = {
        "cart": summary.model_dump(mode="json"),
        "profile": {
            "city": profile.city,
            "address": profile.address,
            "latitude": latitude,
            "longitude": longitude,
            "location_is_estimate": profile.latitude is None,
            "diet": profile.diet,
            "allergens": sorted(profile.allergens),
            "default_budget": profile.default_budget,
        },
        "eta_minutes": eta,
    }

    snapshot["cart"]["items"].sort(
        key=lambda item: item["item_id"]
    )

    fingerprint = sha256(
        json.dumps(snapshot, sort_keys=True).encode("utf-8")
    ).hexdigest()

    return CheckoutState(
        cart, profile, summary, latitude, longitude, eta, fingerprint
    )

def preview_order(
    db: Session,
    user_id: UUID,
    max_total: int | None,
    restrictions: OrderRestrictions | None = None,
) -> OrderPreviewResponse:

    state = checkout_state(db, user_id, max_total, restrictions)

    confirmation = OrderConfirmation(
        user_id=user_id,
        cart_id=state.cart.id,
        cart_version=state.cart.version,
        snapshot_hash=state.snapshot_hash,
        total=state.summary.cart_total,
        max_total=max_total,
        expires_at=datetime.now(UTC) + timedelta(minutes=5),
    )

    db.add(confirmation)
    db.flush()

    return OrderPreviewResponse(
        confirmation_id=confirmation.id,
        expires_at=confirmation.expires_at,
        cart=state.summary,
        eta_minutes=state.eta_minutes,
        delivery_city=state.profile.city,
        delivery_address=state.profile.address,
        delivery_latitude=state.latitude,
        delivery_longitude=state.longitude,
        location_is_estimate=state.profile.latitude is None,
    )


def place_order(
    db: Session,
    user_id: UUID,
    data: PlaceOrderRequest
) -> PlaceOrderResponse:

    db.scalar(
        select(User).where(User.id == user_id).with_for_update()
    )

    confirmation = db.scalar(
        select(OrderConfirmation).where(
            OrderConfirmation.id == data.confirmation_id,
            OrderConfirmation.user_id == user_id
        ).with_for_update()
    )

    if confirmation is None:
        raise HTTPException(404, "Confirmation not found")

    if confirmation.used_at is not None:
        raise HTTPException(409, "Confirmation already used")

    if datetime.now(UTC) >= confirmation.expires_at:
        raise HTTPException(409, "Confirmation expired")

    state = checkout_state(
        db, user_id, confirmation.max_total
    )

    if (
        state.cart.id != confirmation.cart_id
        or state.cart.version != confirmation.cart_version
        or state.snapshot_hash != confirmation.snapshot_hash
        or state.summary.cart_total != confirmation.total
    ):
        raise HTTPException(
            409,
            "Checkout changed. Preview again."
        )

    now = datetime.now(UTC)

    if now >= confirmation.expires_at:
        raise HTTPException(409, "Confirmation expired")

    if confirmation.total > 2000:

        previously_requested = (
            confirmation.extra_confirmation_requested_at is not None
        )

        if not previously_requested or not data.extra_confirmed:

            if not previously_requested:
                confirmation.extra_confirmation_requested_at = now

            return PlaceOrderResponse(
                status="REQUIRES_EXTRA_CONFIRMATION",
                delivery_address=state.profile.address,
                delivery_city=state.profile.city,
                confirmation_id=confirmation.id,
                total=confirmation.total,
                eta_minutes=state.eta_minutes,
                message="Total exceeds 2000 rupees. Please confirm the order again.",
            )

    order = Order(
        user_id=user_id,
        confirmation_id=confirmation.id,
        status="PLACED",
        total=confirmation.total,
        eta_minutes=state.eta_minutes,
        delivery_city=state.profile.city,
        delivery_address=state.profile.address,
        delivery_latitude=state.latitude,
        delivery_longitude=state.longitude,
        pricing_breakdown=state.summary.pricing.model_dump(),
    )
    for item in state.cart.items:

        order.items.append(OrderItem(
            dish_id=item.dish_id,
            restaurant_id=item.dish.restaurant_id,
            dish_name=item.dish.name,
            quantity=item.quantity,
            unit_price=item.dish.price,
            selected_spice_level=item.selected_spice_level,
            removed_ingredients=list(item.removed_ingredients),
            special_instructions=item.special_instructions,
        ))

    # Close invitations atomically with checkout, before the next basket.
    db.execute(update(GroupOrder).where(
        GroupOrder.owner_id == user_id,
        GroupOrder.closed_at.is_(None),
    ).values(closed_at=now))

    state.cart.items.clear()
    state.cart.version += 1

    db.flush()

    # Begin the cancellation countdown after the cart and invitations are settled.
    placed_at = datetime.now(UTC)
    if placed_at >= confirmation.expires_at:
        raise HTTPException(409, "Confirmation expired")
    order.placed_at = order.status_updated_at = placed_at
    confirmation.used_at = placed_at
    db.add(order)
    db.flush()

    return PlaceOrderResponse(
        status="PLACED",
        confirmation_id=confirmation.id,
        order_id=order.id,
        receipt=state.summary,
        delivery_address=order.delivery_address,
        delivery_city=order.delivery_city,
        total=order.total,
        eta_minutes=order.eta_minutes,
        placed_at=order.placed_at,
        cancel_until=order.placed_at + timedelta(
            seconds=CANCELLATION_WINDOW_SECONDS
        ),
        message="Order placed successfully.",
    )
