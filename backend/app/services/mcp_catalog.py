from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select, func, or_
from sqlalchemy.orm import Session

from app.models import UserProfile, Dish, Restaurant

from app.schemas import (
    CatalogFilters,
    MCPFoodMatch,
    MCPFoodMatches,
    RestaurantResponse,
    DishResponse
)

from app.services.catalog import apply_menu_filters
from app.services.delivery import estimate_delivery
from app.services.pricing import calculate_pricing


def search_catalog(
    db: Session,
    user_id: UUID,
    filters: CatalogFilters,
    restaurant_id: str | None = None,
    *,
    meal_terms: tuple[str, ...] = (),
) -> MCPFoodMatches:

    # Fetch the fallback city centre alongside the profile in one round trip.
    centre = select(
        func.lower(Restaurant.city).label("city"),
        func.avg(Restaurant.lat).label("lat"),
        func.avg(Restaurant.lng).label("lng"),
    ).group_by(func.lower(Restaurant.city)).subquery()
    row = db.execute(
        select(UserProfile, centre.c.lat, centre.c.lng)
        .outerjoin(centre, centre.c.city == func.lower(UserProfile.city))
        .where(UserProfile.user_id == user_id)
    ).one_or_none()
    profile = row[0] if row else None

    if profile is None:
        raise HTTPException(409, "A profile is required")

    if filters.city and filters.city.strip().casefold() != profile.city.casefold():
        raise HTTPException(
            409,
            "Search city conflicts with delivery profile"
        )

    if restaurant_id is not None and db.get(Restaurant, restaurant_id) is None:
        raise HTTPException(404, "Restaurant not found")

    latitude = profile.latitude if profile.latitude is not None else row.lat
    longitude = profile.longitude if profile.longitude is not None else row.lng
    if latitude is None or longitude is None:
        raise HTTPException(409, "Delivery city is unavailable")


    stmt = select(Dish, Restaurant).join(Restaurant).where(
        func.lower(Restaurant.city) == profile.city.lower(),
        Restaurant.is_open.is_(True),
        Restaurant.rating >= filters.min_rating,
        Dish.spice_level >= filters.min_spice_level,
    )

    if meal_terms:
        stmt = stmt.where(or_(*(Dish.name.contains(term, autoescape=True) for term in meal_terms)))

    if restaurant_id:
        stmt = stmt.where(Restaurant.id == restaurant_id)

    if filters.restaurant_name:
        stmt = stmt.where(
            func.lower(Restaurant.name).contains(
                filters.restaurant_name.strip().lower(),
                autoescape=True
            )
        )

    if filters.dish_name:
        stmt = stmt.where(
            func.lower(Dish.name).contains(
                filters.dish_name.strip().lower(),
                autoescape=True
            )
        )

    if filters.cuisine:
        stmt = stmt.where(
            func.lower(Restaurant.cuisine) == filters.cuisine.strip().lower()
        )

    if profile.diet in ("veg", "jain"):
        stmt = stmt.where(Dish.veg_type == "veg")

    elif profile.diet == "eggetarian":
        stmt = stmt.where(
            Dish.veg_type.in_(["veg", "egg"])
        )

    blocked = sorted(
        set(profile.allergens) | set(filters.allergens)
    )

    stmt = apply_menu_filters(
        stmt,
        max_price=filters.max_price,
        veg_type=filters.veg_type,
        jain_only=filters.jain_only or profile.diet == "jain",
        allergens=blocked,
        avoid_ingredients=filters.avoid_ingredients,
    )

    matches = []

    for dish, restaurant in db.execute(stmt):

        distance, eta = estimate_delivery(
            latitude,
            longitude,
            restaurant.lat,
            restaurant.lng,
            dish.prep_minutes
        )

        pricing = calculate_pricing(
            dish.price * filters.quantity,
            distance
        )

        if filters.max_eta is not None and eta > filters.max_eta:
            continue

        if filters.max_total is not None and pricing.total > filters.max_total:
            continue

        matches.append(MCPFoodMatch(
            restaurant=RestaurantResponse.model_validate(restaurant),
            dish=DishResponse.model_validate(dish),
            distance_km=round(distance, 2),
            eta_minutes=eta,
            pricing=pricing,
        ))

    matches.sort(
        key=lambda item: (
            item.eta_minutes,
            -item.dish.rating,
            item.dish.id
        )
    )

    return MCPFoodMatches(
        matches=matches[:filters.limit],
        quantity=filters.quantity,
        location_is_estimate=profile.latitude is None,
    )
