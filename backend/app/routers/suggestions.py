from datetime import UTC, datetime, timedelta, timezone

from fastapi import APIRouter

from app.models import UserProfile
from app.routers.groups import CurrentUser, DB
from app.schemas import CatalogFilters
from app.services.mcp_catalog import search_catalog


router = APIRouter(prefix="/api/suggestions", tags=["Suggestions"])

MEALS = {
    "Breakfast": ("Dosa", "Idli", "Upma", "Paratha", "Medu Vada"),
    "Lunch": ("Thali", "Biryani", "Rice", "Khichdi", "Bowl"),
    "Evening snacks": ("Chaat", "Puri", "Pav", "Dabeli", "Roll", "Chikki"),
    "Dinner": ("Biryani", "Paneer", "Chicken", "Dal", "Noodles", "Thali"),
    "Late night": ("Roll", "Khichdi", "Brownie", "Custard", "Gulab Jamun"),
}


def meal_at(hour: int) -> str:
    if 5 <= hour < 11:
        return "Breakfast"
    if 11 <= hour < 16:
        return "Lunch"
    if 16 <= hour < 19:
        return "Evening snacks"
    if 19 <= hour < 23:
        return "Dinner"
    return "Late night"


def meal_window(local_time: datetime) -> dict:
    meal = meal_at(local_time.hour)
    next_hour = next(hour for hour in (5, 11, 16, 19, 23, 29) if hour > local_time.hour)
    midnight = local_time.replace(hour=0, minute=0, second=0, microsecond=0)
    boundary = midnight + timedelta(hours=next_hour)
    return {"meal": meal, "refresh_in_seconds": (boundary - local_time).total_seconds()}


@router.get("")
def suggestions(user: CurrentUser, db: DB):
    local_time = datetime.now(UTC).astimezone(timezone(timedelta(hours=5, minutes=30)))
    window = meal_window(local_time)
    meal = window["meal"]
    profile = db.get(UserProfile, user.id)
    if not profile:
        return {**window, "matches": []}

    matches = search_catalog(db, user.id, CatalogFilters(
        max_total=profile.default_budget, limit=100,
    ), meal_terms=MEALS[meal]).matches
    selected = {}
    for match in matches:
        family = match.dish.name.partition(" (")[0]
        selected.setdefault(family, match)
        if len(selected) == 3:
            break
    return {**window, "matches": list(selected.values())}
