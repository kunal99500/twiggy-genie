from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models import Cart, CartItem, Dish, User, UserProfile
from app.schemas import CartAddRequest, CartAddResponse, CartLineResponse, CartResponse, CartQuantityRequest
from app.schemas import OrderRestrictions
from app.services.pricing import quote_cart


def validate_dish(
    profile: UserProfile, dish: Dish, restrictions: OrderRestrictions | None = None
):
    if not dish.restaurant.is_open:
        raise HTTPException(409, "Restaurant is closed")

    if dish.restaurant.city.casefold() != profile.city.casefold():
        raise HTTPException(409, "Restaurant is outside your delivery city")

    if profile.diet in ("veg", "jain") and dish.veg_type != "veg":
        raise HTTPException(409, "Dish conflicts with your diet")

    if profile.diet == "eggetarian" and dish.veg_type not in ("veg", "egg"):
        raise HTTPException(409, "Dish conflicts with your diet")

    if profile.diet == "jain" and not dish.jain_friendly:
        raise HTTPException(409, "Dish is not Jain-friendly")

    blocked = set(profile.allergens)
    if restrictions:
        if restrictions.veg_type and restrictions.veg_type != dish.veg_type:
            raise HTTPException(409, "Dish conflicts with your requested diet")
        if restrictions.jain_only and (dish.veg_type != "veg" or not dish.jain_friendly):
            raise HTTPException(409, "Dish is not Jain-friendly")
        blocked.update(restrictions.allergens)

    conflict = blocked.intersection(dish.allergens)

    if conflict:
        raise HTTPException(
            409,
            f"Blocked allergens: {', '.join(sorted(conflict))}"
        )


def load_cart(db: Session, user_id: UUID) -> Cart | None:
    stmt = select(Cart).where(Cart.user_id == user_id).options(
        joinedload(Cart.items).joinedload(CartItem.dish).joinedload(Dish.restaurant)
    )
    return db.execute(stmt).unique().scalar_one_or_none()


def add_to_cart(
    db: Session,
    user_id: UUID,
    data: CartAddRequest
) -> CartAddResponse:

    db.scalar(
        select(User).where(User.id == user_id).with_for_update()
    )

    profile = db.get(UserProfile, user_id)

    if profile is None:
        raise HTTPException(409, "A profile is required")

    result, _ = add_cart_line(db, profile, data)
    return result


def add_cart_line(
    db: Session,
    profile: UserProfile,
    data: CartAddRequest,
    *,
    guest: UserProfile | None = None,
) -> tuple[CartAddResponse, CartResponse]:
    """Apply a contribution while the caller holds the cart owner's lock."""
    user_id = profile.user_id
    dish = db.get(Dish, data.dish_id, options=[joinedload(Dish.restaurant)])

    if dish is None:
        raise HTTPException(404, "Dish not found")

    validate_dish(profile, dish, data)
    if guest:
        validate_dish(guest, dish)
    spice = data.selected_spice_level

    if spice is not None and spice != dish.spice_level:
        if spice not in (dish.customizable_spice_levels or []):
            raise HTTPException(
                409,
                "Requested spice adjustment is unavailable"
            )

    removed = sorted({
        name.strip().lower()
        for name in data.removed_ingredients
        if name.strip()
    })

    if not set(removed).issubset(dish.removable_ingredients or []):
        raise HTTPException(409, "Ingredient removal is unavailable")

    instructions = data.special_instructions

    if instructions and not dish.supports_special_instructions:
        raise HTTPException(409, "Special instructions are unavailable")

    cart = load_cart(db, user_id)

    if cart is None:
        cart = Cart(user_id=user_id, version=0)
        db.add(cart)



    # A guest's portion must never merge into another person's cart line.
    guest_id = guest.user_id if guest and guest.user_id != user_id else None
    item = next((
        existing for existing in cart.items
        if existing.guest_id == guest_id
        and existing.dish_id == dish.id
        and existing.selected_spice_level == spice
        and existing.removed_ingredients == removed
        and existing.special_instructions == instructions
    ), None)

    if item is None:
        item = CartItem(
            guest_id=guest_id,
            dish=dish,
            quantity=data.quantity,
            selected_spice_level=spice,
            removed_ingredients=removed,
            special_instructions=instructions,
        )

        cart.items.append(item)

    else:
        if item.quantity + data.quantity > 100:
            raise HTTPException(409, "Maximum quantity is 100")

        item.quantity += data.quantity

    cart.version += 1

    db.flush()

    summary = summarize_cart(db, profile, cart)
    new_total = summary.cart_total

    if data.max_total is not None and new_total > data.max_total:
        raise HTTPException(
            409,
            "Cart would exceed the requested budget"
        )

    added = CartAddResponse(
        cart_id=cart.id,
        item_id=item.id,
        dish_id=dish.id,
        quantity=item.quantity,
        cart_total=new_total,
        cart_version=cart.version,
        above_default_budget=new_total > profile.default_budget,
        requires_extra_confirmation=new_total > 2000,
        pricing=summary.pricing,
    )
    return added, summary


def view_cart(db: Session, user_id: UUID) -> CartResponse:
    profile = db.get(UserProfile, user_id)

    if profile is None:
        raise HTTPException(409, "A profile is required")

    return summarize_cart(db, profile, load_cart(db, user_id))


def summarize_cart(
    db: Session, profile: UserProfile, cart: Cart | None, *, location=None
) -> CartResponse:
    lines = []
    items = cart.items if cart is not None else []
    # Share anonymous labels rather than account IDs or email addresses.
    guests = sorted({item.guest_id for item in items if item.guest_id is not None})
    labels = {guest_id: f"Guest {number}" for number, guest_id in enumerate(guests, 1)}

    for item in items:
        dish = item.dish

        lines.append(CartLineResponse(
            item_id=item.id,
            guest_label=labels.get(item.guest_id),
            dish_id=dish.id,
            dish_name=dish.name,
            restaurant_id=dish.restaurant_id,
            restaurant_name=dish.restaurant.name,
            quantity=item.quantity,
            unit_price=dish.price,
            line_total=item.quantity * dish.price,
            selected_spice_level=item.selected_spice_level,
            removed_ingredients=item.removed_ingredients,
            special_instructions=item.special_instructions,
        ))

    pricing = quote_cart(db, profile, items, location=location)
    total = pricing.total

    return CartResponse(
        cart_id=cart.id if cart is not None else None,
        items=lines,
        cart_total=total,
        cart_version=cart.version if cart is not None else 0,
        above_default_budget=total > profile.default_budget,
        requires_extra_confirmation=total > 2000,
        pricing=pricing,
    )

def get_owned_cart_item(
    db: Session,
    user_id: UUID,
    item_id: UUID
):
    db.scalar(
        select(User).where(User.id == user_id).with_for_update()
    )

    cart = load_cart(db, user_id)

    if cart is None:
        raise HTTPException(404, "Cart item not found")

    item = next((item for item in cart.items if item.id == item_id), None)

    if item is None:
        raise HTTPException(404, "Cart item not found")

    return cart, item


def update_quantity(
    db: Session,
    user_id: UUID,
    item_id: UUID,
    data: CartQuantityRequest
) -> CartResponse:

    cart, item = get_owned_cart_item(db, user_id, item_id)

    if data.quantity > item.quantity:
        profile = db.get(UserProfile, user_id)

        if profile is None:
            raise HTTPException(409, "A profile is required")

        validate_dish(profile, item.dish, data)

    if item.quantity != data.quantity:
        item.quantity = data.quantity
        cart.version += 1

    db.flush()

    summary = summarize_cart(db, db.get(UserProfile, user_id), cart)

    if data.max_total is not None and summary.cart_total > data.max_total:
        raise HTTPException(
            409,
            "Cart would exceed the requested budget"
        )

    return summary


def remove_item(
    db: Session,
    user_id: UUID,
    item_id: UUID
) -> CartResponse:

    cart, item = get_owned_cart_item(db, user_id, item_id)

    cart.items.remove(item)
    cart.version += 1

    db.flush()

    return summarize_cart(db, db.get(UserProfile, user_id), cart)
