import json
import re
from typing import Annotated
from urllib.parse import urlencode
from urllib.request import urlopen

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db, settings
from app.models import User, UserProfile
from app.security import get_current_user
from app.services.delivery import delivery_location


router = APIRouter(prefix="/api/location", tags=["Delivery location"])


class Pin(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)


class Search(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    address: str = Field(min_length=3, max_length=500)


class SavePoint(Pin):
    model_config = ConfigDict(str_strip_whitespace=True)
    address: str = Field(min_length=3, max_length=500)


class DeliveryPoint(Pin):
    city: str
    address: str | None
    is_estimate: bool


def get_profile(db: Session, user: User) -> UserProfile:
    profile = db.get(UserProfile, user.id)

    if profile is None:
        raise HTTPException(409, "A profile is required")

    return profile


def read_point(db: Session, profile: UserProfile) -> DeliveryPoint:
    lat, lng = delivery_location(db, profile)

    return DeliveryPoint(
        latitude=lat,
        longitude=lng,
        city=profile.city,
        address=profile.address,
        is_estimate=profile.latitude is None,
    )


@router.get("", response_model=DeliveryPoint)
def get_location(
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    return read_point(db, get_profile(db, user))


def city_key(value: str) -> str:
    name = value.strip().casefold()
    aliases = {
        "bangalore": "bengaluru",
        "bombay": "mumbai",
        "madras": "chennai",
        "new delhi": "delhi",
    }
    return aliases.get(name, name)


def search_terms(address: str) -> list[str]:
    text = " ".join(address.split()).strip(", ")
    if not text:
        raise HTTPException(422, "Enter a street, locality or PIN code.")
    terms = [text]
    short = re.sub(r"[\s,]+[1-9]\d{5}$", "", text).rstrip(", ")
    if short and short != text:
        terms.append(short)
    return terms


@router.post("/resolve", response_model=list[DeliveryPoint])
def resolve_location(
    data: Search | Pin,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    profile = get_profile(db, user)
    city = profile.city
    manual = isinstance(data, Search)

    if manual:
        lat, lng = delivery_location(db, profile)

    db.close()

    key = settings.geoapify_api_key
    if not key or not key.get_secret_value():
        raise HTTPException(503, "Address lookup is unavailable.")

    if manual:
        terms = search_terms(data.address)
        options = {
            "filter": "countrycode:in",
            "bias": f"proximity:{lng},{lat}",
        }
        queries = [("search", {**options, "text": term}) for term in terms]
        if any(char.isalpha() for char in terms[-1]):
            queries.append(("autocomplete", {**options, "text": terms[-1]}))
    else:
        queries = [("reverse", {"lat": data.latitude, "lon": data.longitude})]

    try:
        for attempt, (endpoint, query) in enumerate(queries):
            params = urlencode({
                **query,
                "format": "json",
                "limit": 5 if manual else 1,
                "apiKey": key.get_secret_value(),
            })
            url = f"https://api.geoapify.com/v1/geocode/{endpoint}?{params}"

            with urlopen(url, timeout=8) as response:
                results = json.load(response)["results"]

            matches = []
            for match in results:
                match_city = match.get("city") or ""
                if not match_city and city_key(match.get("state") or "") == "delhi":
                    match_city = "Delhi"

                if city_key(match_city) != city_key(city):
                    continue

                if manual and match.get("result_type") in {
                    "country", "state", "county", "city", "district",
                }:
                    continue

                if manual and match.get("rank", {}).get("confidence", 0) < 0.5:
                    continue

                point = (
                    Pin(latitude=match["lat"], longitude=match["lon"])
                    if manual else data
                )
                matches.append(DeliveryPoint(
                    **point.model_dump(),
                    city=city,
                    address=match["formatted"],
                    is_estimate=attempt > 0,
                ))

            if matches:
                return matches

    except (OSError, ValueError, KeyError, TypeError):
        raise HTTPException(502, "Address lookup failed. Try again.") from None

    raise HTTPException(
        404,
        f"No matching location in {city}. Try a street, landmark or PIN code.",
    )


@router.put("", response_model=DeliveryPoint)
def save_location(
    data: SavePoint,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    db.scalar(select(User).where(User.id == user.id).with_for_update())

    profile = get_profile(db, user)
    profile.latitude = data.latitude
    profile.longitude = data.longitude
    profile.address = data.address

    result = read_point(db, profile)
    db.commit()

    return result


@router.put("/address", response_model=DeliveryPoint)
def save_written_address(
    data: Search,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    db.scalar(select(User.id).where(User.id == user.id).with_for_update())
    profile = get_profile(db, user)
    if profile.address != data.address:
        # A previously saved pin belongs to the previous address.
        profile.latitude = profile.longitude = None
    profile.address = data.address
    result = read_point(db, profile)
    db.commit()
    return result
