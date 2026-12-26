import json
from urllib.parse import urlencode
from urllib.request import urlopen
from uuid import UUID

from fastapi import HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import settings
from app.models import Order, OrderItem, Restaurant, UserProfile


class RiderRoute(BaseModel):
    stops: list[tuple[float, float]]
    path: list[tuple[float, float]]
    source: str
    estimated_destination: bool


def road_path(
    stops: list[tuple[float, float]],
) -> list[tuple[float, float]] | None:
    key = settings.geoapify_api_key
    if not key or not key.get_secret_value():
        return None

    params = urlencode({
        "waypoints": "|".join(f"{lat},{lng}" for lat, lng in stops),
        "mode": "motorcycle",
        "type": "short",
        "apiKey": key.get_secret_value(),
    })

    try:
        with urlopen(
            f"https://api.geoapify.com/v1/routing?{params}",
            timeout=5,
        ) as response:
            geometry = json.load(response)["features"][0]["geometry"]

        lines = geometry["coordinates"]
        if geometry["type"] == "LineString":
            lines = [lines]

        # GeoJSON uses longitude first. Leaflet expects latitude first.
        points = [
            (float(lat), float(lng))
            for line in lines
            for lng, lat, *_ in line
        ]

        if len(points) < 2 or any(
            not (-90 <= lat <= 90 and -180 <= lng <= 180)
            for lat, lng in points
        ):
            return None

        return points

    except (OSError, ValueError, KeyError, IndexError, TypeError):
        return None


def rider_route(
    db: Session,
    user_id: UUID,
    order_id: UUID,
) -> RiderRoute:
    order = db.scalar(
        select(Order).where(
            Order.id == order_id,
            Order.user_id == user_id,
        )
    )

    if order is None:
        raise HTTPException(404, "Order not found")

    pickups = db.execute(
        select(Restaurant.id, Restaurant.lat, Restaurant.lng)
        .join(OrderItem, OrderItem.restaurant_id == Restaurant.id)
        .where(OrderItem.order_id == order.id)
        .distinct()
        .order_by(Restaurant.id)
    ).all()

    if not pickups:
        raise HTTPException(409, "No pickup location is available")

    destination = (order.delivery_latitude, order.delivery_longitude)
    stops = [(row.lat, row.lng) for row in pickups] + [destination]

    profile = db.get(UserProfile, user_id)
    estimated = (
        profile is None
        or (profile.latitude, profile.longitude) != destination
    )

    # Release the database connection before contacting the routing provider.
    db.close()

    path = road_path(stops)

    return RiderRoute(
        stops=stops,
        path=path or stops,
        source="geoapify" if path else "direct",
        estimated_destination=estimated,
    )