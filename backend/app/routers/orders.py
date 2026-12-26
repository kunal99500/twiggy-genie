from datetime import UTC, datetime
from typing import Annotated

from sqlalchemy import select
from sqlalchemy.orm import selectinload
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Order, Restaurant, User
from app.schemas import (
    PreviewOrderRequest,
    OrderPreviewResponse,
    PlaceOrderRequest,
    PlaceOrderResponse,
    OrderTrackingResponse,
)
from app.security import get_current_user
from app.services.orders import preview_order, place_order
from app.services.tracking import track_order, cancel_order, order_schedule, advance_status
from app.services.rider_route import RiderRoute, rider_route


router = APIRouter(prefix="/api/orders", tags=["Orders"])


@router.post("/preview", response_model=OrderPreviewResponse)
def preview(
    data: PreviewOrderRequest,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    result = preview_order(db, user.id, data.max_total, data)
    db.commit()
    return result


@router.post("/place", response_model=PlaceOrderResponse)
def place(
    data: PlaceOrderRequest,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    result = place_order(db, user.id, data)
    db.commit()
    return result


@router.get("/history")
def history(
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    offset: int = Query(0, ge=0),
):
    orders = db.scalars(
        select(Order).where(Order.user_id == user.id)
        .options(selectinload(Order.items))
        .order_by(Order.placed_at.desc(), Order.id.desc()).offset(offset).limit(11)
    ).all()
    ids = {item.restaurant_id for order in orders for item in order.items}
    names = dict(db.execute(select(Restaurant.id, Restaurant.name).where(Restaurant.id.in_(ids))).all())
    result = []
    now = datetime.now(UTC)
    for order in orders[:10]:
        if order.status not in ("CANCELLED", "DELIVERED"):
            advance_status(order, order_schedule(db, order), now)
        result.append({
            "order_id": order.id, "status": order.status, "placed_at": order.placed_at,
            "total": order.total, "eta_minutes": order.eta_minutes,
            "delivery_address": order.delivery_address, "delivery_city": order.delivery_city,
            "pricing": order.pricing_breakdown,
            "items": [{
                "name": item.dish_name, "quantity": item.quantity, "unit_price": item.unit_price,
                "restaurant": names.get(item.restaurant_id, item.restaurant_id),
            } for item in order.items],
        })
    # History is read-only. The tracking service owns persisted status changes.
    db.rollback()
    return {"orders": result, "has_more": len(orders) > 10}


@router.get("/{order_id}", response_model=OrderTrackingResponse)
def track(
    order_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    result = track_order(db, user.id, order_id)
    db.commit()
    return result


@router.post("/{order_id}/cancel", response_model=OrderTrackingResponse)
def cancel(
    order_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    result = cancel_order(db, user.id, order_id)
    db.commit()
    return result


@router.get("/{order_id}/route", response_model=RiderRoute)
def get_rider_route(
    order_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    return rider_route(db, user.id, order_id)
