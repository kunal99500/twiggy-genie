from math import radians, sin, cos, sqrt, atan2, ceil
from fastapi import HTTPException
from sqlalchemy import select, func
from sqlalchemy.orm import Session

from app.models import UserProfile, Restaurant


def distance_km(lat1, lng1, lat2, lng2):
    lat1, lng1, lat2, lng2 = map(
        radians, (lat1, lng1, lat2, lng2)
    )

    dlat = lat2 - lat1
    dlng = lng2 - lng1

    a = (
        sin(dlat / 2) ** 2
        + cos(lat1) * cos(lat2) * sin(dlng / 2) ** 2
    )

    a = min(1.0, max(0.0, a))

    c = 2 * atan2(sqrt(a), sqrt(1 - a))

    return 6371 * c


def estimate_delivery(
    user_lat,
    user_lng,
    restaurant_lat,
    restaurant_lng,
    prep_minutes
):
    road_km = distance_km(
        user_lat,
        user_lng,
        restaurant_lat,
        restaurant_lng
    ) * 1.3

    travel_minutes = ceil((road_km / 20) * 60)

    return road_km, prep_minutes + travel_minutes

def route_metrics(items, latitude, longitude):

    restaurants = {
        item.dish.restaurant_id: item.dish.restaurant
        for item in items
    }

    stops = [
        (r.lat, r.lng)
        for _, r in sorted(restaurants.items())
    ]

    stops.append((latitude, longitude))

    total_km = 0.0
    travel_minutes = 0

    for start, end in zip(stops, stops[1:]):

        distance, minutes = estimate_delivery(
            end[0], end[1], start[0], start[1], 0
        )

        total_km += distance
        travel_minutes += minutes

    return total_km, travel_minutes


def delivery_location(db: Session, profile: UserProfile):

    if profile.latitude is not None and profile.longitude is not None:
        return profile.latitude, profile.longitude

    latitude, longitude = db.execute(
        select(
            func.avg(Restaurant.lat),
            func.avg(Restaurant.lng)
        ).where(
            func.lower(Restaurant.city) == profile.city.lower()
        )
    ).one()

    if latitude is None or longitude is None:
        raise HTTPException(409, "Delivery city is unavailable")

    return float(latitude), float(longitude)