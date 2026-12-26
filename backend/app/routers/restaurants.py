from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import func, select

from app.models import Restaurant, Dish
from app.database import get_db
from app.services.catalog import apply_menu_filters
from app.services.delivery import estimate_delivery

from app.schemas import Allergen, RestaurantResponse, DishResponse, FoodSearchResult

router = APIRouter(
    prefix="/api/restaurants",
    tags=["Restaurants"]
)

@router.get("", response_model=list[RestaurantResponse])
def search_restaurants(
    db: Annotated[Session, Depends(get_db)],
    city: str | None = None,
    cuisine: str | None = None,
    min_rating: Annotated[float, Query(ge=0, le=5)] = 0,
    open_only: bool = True,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    stmt = select(Restaurant).where(
        Restaurant.rating >= min_rating
    )

    if city is not None:
        stmt = stmt.where(
            func.lower(Restaurant.city) == city.strip().lower()
        )

    if cuisine is not None:
        stmt = stmt.where(
            func.lower(Restaurant.cuisine) == cuisine.strip().lower()
        )

    if open_only:
        stmt = stmt.where(Restaurant.is_open.is_(True))

    stmt = stmt.order_by(Restaurant.rating.desc(), Restaurant.id)

    stmt = stmt.offset(offset).limit(limit)

    return db.scalars(stmt).all()


@router.get("/{restaurant_id}/menu", response_model=list[DishResponse])
def get_menu(
    restaurant_id: str,
    db: Annotated[Session, Depends(get_db)],
    max_price: Annotated[int | None, Query(ge=0)] = None,
    min_rating: Annotated[float, Query(ge=0, le=5)] = 0,
    veg_type: Literal["veg", "egg", "nonveg"] | None = None,
    jain_only: bool = False,
    spice_level: Annotated[int | None, Query(ge=0, le=5)] = None,
    allergens: Annotated[list[Allergen] | None, Query()] = None,
    avoid_ingredients: Annotated[list[str] | None, Query()] = None,
):
    if db.get(Restaurant, restaurant_id) is None:
        raise HTTPException(
            status_code=404,
            detail="Restaurant not found"
        )

    stmt = select(Dish).where(
        Dish.restaurant_id == restaurant_id
    )

    stmt = apply_menu_filters(
        stmt,
        max_price=max_price,
        min_rating=min_rating,
        veg_type=veg_type,
        jain_only=jain_only,
        spice_level=spice_level,
        allergens=allergens,
        avoid_ingredients=avoid_ingredients
    )

    stmt = stmt.order_by(Dish.rating.desc(), Dish.id)

    return db.scalars(stmt).all()

@router.get("/search", response_model=list[FoodSearchResult])
def search_food(
    db: Annotated[Session, Depends(get_db)],
    city: str,
    latitude: Annotated[float, Query(ge=-90, le=90)],
    longitude: Annotated[float, Query(ge=-180, le=180)],
    cuisine: str | None = None,
    max_price: Annotated[int | None, Query(ge=0)] = None,
    min_rating: Annotated[float, Query(ge=0, le=5)] = 0,
    veg_type: Literal["veg", "egg", "nonveg"] | None = None,
    jain_only: bool = False,
    min_spice_level: Annotated[int, Query(ge=0, le=5)] = 0,
    allergens: Annotated[list[Allergen] | None, Query()] = None,
    avoid_ingredients: Annotated[list[str] | None, Query()] = None,
    max_eta: Annotated[int | None, Query(ge=1)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
):
    stmt = select(Dish, Restaurant).join(Restaurant).where(
        func.lower(Restaurant.city) == city.strip().lower(),
        Restaurant.is_open.is_(True),
        Restaurant.rating >= min_rating,
        Dish.spice_level >= min_spice_level,
    )

    if cuisine is not None:
        stmt = stmt.where(
            func.lower(Restaurant.cuisine) == cuisine.strip().lower()
        )

    stmt = apply_menu_filters(
        stmt,
        max_price=max_price,
        veg_type=veg_type,
        jain_only=jain_only,
        allergens=allergens,
        avoid_ingredients=avoid_ingredients,
    )

    results = []

    for dish, restaurant in db.execute(stmt):
        distance, eta = estimate_delivery(
            latitude,
            longitude,
            restaurant.lat,
            restaurant.lng,
            dish.prep_minutes
        )

        if max_eta is not None and eta > max_eta:
            continue

        results.append(
            FoodSearchResult(
                restaurant=RestaurantResponse.model_validate(restaurant),
                dish=DishResponse.model_validate(dish),
                distance_km=round(distance, 2),
                eta_minutes=eta,
            )
        )

    results.sort(
        key=lambda item: (
            item.eta_minutes,
            -item.dish.rating,
            item.dish.id
        )
    )

    return results[:limit]
