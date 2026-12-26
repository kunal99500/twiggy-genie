from decimal import Decimal, ROUND_HALF_UP, ROUND_CEILING
from sqlalchemy.orm import Session

from app.models import UserProfile
from app.schemas import PricingBreakdown
from app.services.delivery import delivery_location, route_metrics


PLATFORM_FEE = 5
GST_RATE = Decimal("0.05")

FREE_DELIVERY_MINIMUM = 150
FREE_DELIVERY_DISTANCE_KM = Decimal("7")

SMALL_ORDER_DELIVERY_FEE = 30
DISTANCE_RATE = Decimal("10")


def calculate_pricing(
    subtotal: int,
    route_km: float
) -> PricingBreakdown:
    distance = Decimal(str(route_km))

    if subtotal == 0:
        return PricingBreakdown(
            food_subtotal=0,
            platform_fee=0,
            gst=0,
            delivery_fee=0,
            distance_km=0,
            total=0,
        )

    gst = int(
        (Decimal(subtotal) * GST_RATE).quantize(
            Decimal("1"),
            rounding=ROUND_HALF_UP,
        )
    )

    delivery_fee = 0

    if subtotal < FREE_DELIVERY_MINIMUM:
        delivery_fee += SMALL_ORDER_DELIVERY_FEE

    if distance > FREE_DELIVERY_DISTANCE_KM:
        billable_km = distance - FREE_DELIVERY_DISTANCE_KM
        delivery_fee += int(
            (billable_km * DISTANCE_RATE).to_integral_value(
                rounding=ROUND_CEILING,
            )
        )

    return PricingBreakdown(
        food_subtotal=subtotal,
        platform_fee=PLATFORM_FEE,
        gst=gst,
        delivery_fee=delivery_fee,
        distance_km=round(route_km, 2),
        total=subtotal + PLATFORM_FEE + gst + delivery_fee,
    )


def quote_cart(
    db: Session,
    profile: UserProfile,
    items,
    *,
    location: tuple[float, float] | None = None,
) -> PricingBreakdown:
    if not items:
        return calculate_pricing(0, 0)

    subtotal = sum(
        item.quantity * item.dish.price
        for item in items
    )

    latitude, longitude = location or delivery_location(db, profile)
    distance, _ = route_metrics(items, latitude, longitude)

    return calculate_pricing(subtotal, distance)
