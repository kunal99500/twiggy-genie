from datetime import UTC, datetime, timedelta
from math import ceil
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select, func
from sqlalchemy.orm import Session

from app.models import Order, OrderItem, Dish
from app.schemas import (
    OrderTrackingResponse,
    CANCELLATION_WINDOW_SECONDS,
)


SIMULATION_SECONDS_PER_MINUTE = 2


def get_owned_order(
    db: Session,
    user_id: UUID,
    order_id: UUID,
) -> Order:
    order = db.scalar(
        select(Order).where(
            Order.id == order_id,
            Order.user_id == user_id,
        ).with_for_update()
    )

    if order is None:
        raise HTTPException(404, "Order not found")

    return order


def order_schedule(db: Session, order: Order):
    prep = db.scalar(
        select(func.max(Dish.prep_minutes))
        .join(OrderItem, OrderItem.dish_id == Dish.id)
        .where(OrderItem.order_id == order.id)
    ) or 0

    accepted_at = order.placed_at + timedelta(
        seconds=CANCELLATION_WINDOW_SECONDS
    )

    preparing_at = accepted_at + timedelta(seconds=2)

    out_at = accepted_at + timedelta(
        seconds=max(4, prep * SIMULATION_SECONDS_PER_MINUTE)
    )

    travel_seconds = max(
        2,
        (order.eta_minutes - prep) * SIMULATION_SECONDS_PER_MINUTE,
    )

    delivered_at = out_at + timedelta(seconds=travel_seconds)

    return [
        ("PLACED", order.placed_at),
        ("ACCEPTED", accepted_at),
        ("PREPARING", preparing_at),
        ("OUT_FOR_DELIVERY", out_at),
        ("DELIVERED", delivered_at),
    ]


def advance_status(order: Order, schedule, now: datetime):
    if order.status in ("CANCELLED", "DELIVERED"):
        return

    for status, timestamp in reversed(schedule):
        if now >= timestamp:
            if order.status != status:
                order.status = status
                order.status_updated_at = timestamp
            break


def cancellation_allowed(order: Order, now: datetime) -> bool:
    deadline = order.placed_at + timedelta(
        seconds=CANCELLATION_WINDOW_SECONDS
    )

    return order.status == "PLACED" and now < deadline


def tracking_response(
    order: Order,
    schedule,
    now: datetime,
) -> OrderTrackingResponse:
    cancel_until = schedule[1][1]
    delivered_at = schedule[-1][1]

    can_cancel = cancellation_allowed(order, now)

    cancel_seconds = (
        max(0, ceil((cancel_until - now).total_seconds()))
        if can_cancel else 0
    )

    remaining = 0

    if order.status not in ("CANCELLED", "DELIVERED"):
        remaining = min(
            order.eta_minutes,
            max(
                0,
                ceil(
                    (delivered_at - max(now, cancel_until)).total_seconds()
                    / SIMULATION_SECONDS_PER_MINUTE
                ),
            ),
        )

    return OrderTrackingResponse(
        order_id=order.id,
        delivery_address=order.delivery_address,
        delivery_city=order.delivery_city,
        status=order.status,
        total=order.total,
        eta_minutes=order.eta_minutes,
        remaining_eta_minutes=remaining,
        placed_at=order.placed_at,
        status_updated_at=order.status_updated_at,
        cancel_until=cancel_until,
        can_cancel=can_cancel,
        cancellation_seconds_remaining=cancel_seconds,
        delivery_started_at=schedule[-2][1],
        simulated_delivery_at=delivered_at,
    )


def track_order(
    db: Session,
    user_id: UUID,
    order_id: UUID,
) -> OrderTrackingResponse:
    order = get_owned_order(db, user_id, order_id)

    schedule = order_schedule(db, order)
    now = datetime.now(UTC)

    advance_status(order, schedule, now)

    db.flush()

    return tracking_response(order, schedule, now)


def cancel_order(
    db: Session,
    user_id: UUID,
    order_id: UUID,
) -> OrderTrackingResponse:
    # Measure the request before waiting for the order row lock.
    now = datetime.now(UTC)
    order = get_owned_order(db, user_id, order_id)

    if order.status != "CANCELLED":
        if not cancellation_allowed(order, now):
            raise HTTPException(
                409,
                "Cancellation window has closed",
            )

        order.status = "CANCELLED"
        order.status_updated_at = now

    db.flush()

    return tracking_response(
        order,
        order_schedule(db, order),
        now,
    )
