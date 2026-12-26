from urllib.parse import urlsplit
from uuid import UUID
from typing import Literal


from anyio import to_thread
from fastapi import HTTPException

from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import AccessToken
from mcp.server.auth.settings import AuthSettings
from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.database import engine, settings
from app.schemas import CartResponse, CartQuantityRequest
from app.security import authenticated_user
from app.services.cart import view_cart,  update_quantity, remove_item
from typing import Literal

from app.schemas import (
    Allergen,
    CatalogFilters,
    MCPFoodMatches,
    CartAddRequest,
    CartAddResponse,
    OrderPreviewResponse,
    OrderRestrictions,
    PlaceOrderRequest,
    PlaceOrderResponse,
    OrderTrackingResponse
)

from app.services.mcp_catalog import search_catalog
from app.services.cart import add_to_cart
from app.services.orders import preview_order, place_order
from app.services.tracking import track_order, cancel_order


class TwiggyTokenVerifier:

    async def verify_token(
        self,
        token: str
    ) -> AccessToken | None:

        def verify():
            with Session(engine) as db:
                user = authenticated_user(db, token)
                return user.id if user else None

        user_id = await to_thread.run_sync(verify)
        if user_id is None:
            return None
        return AccessToken(
            token=token,
            client_id=str(user_id),
            subject=str(user_id),
            scopes=[],
            expires_at=None,
        )
base_url = settings.mcp_base_url.rstrip("/")
public_host = urlsplit(base_url).netloc


mcp = FastMCP(
    "Twiggy Genie",
    streamable_http_path="/mcp",
    stateless_http=True,
    json_response=True,

    token_verifier=TwiggyTokenVerifier(),

    auth=AuthSettings(
        issuer_url=base_url,
        resource_server_url=f"{base_url}/mcp",
        validate_token_resource=False,
    ),

    transport_security=TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=[
            public_host,
            "127.0.0.1:*",
            "localhost:*"
        ],
        allowed_origins=[
            base_url,
            "http://127.0.0.1:*",
            "http://localhost:*"
        ],
    ),
)

def mcp_user_id() -> UUID:

    access = get_access_token()

    if access is None or access.subject is None:
        raise ToolError("Authentication required")

    return UUID(access.subject)


def read_user_cart(user_id: UUID) -> CartResponse:

    with Session(engine) as db:

        try:
            return view_cart(db, user_id)

        except HTTPException as exc:
            raise ToolError(str(exc.detail)) from None

        except SQLAlchemyError:
            raise ToolError("Database unavailable") from None


@mcp.tool(name="view_cart")
async def view_cart_tool() -> CartResponse:
    """Return the authenticated user's cart and complete price breakdown."""

    return await to_thread.run_sync(
        read_user_cart,
        mcp_user_id()
    )

def run_mcp_service(user_id, service, *args):

    with Session(engine) as db:

        try:
            result = service(db, user_id, *args)

            db.commit()

            return result

        except HTTPException as exc:
            raise ToolError(str(exc.detail)) from None

        except SQLAlchemyError:
            raise ToolError("Database unavailable") from None


async def call_service(service, *args):

    return await to_thread.run_sync(
        run_mcp_service,
        mcp_user_id(),
        service,
        *args
    )


@mcp.tool(name="search_restaurants")
async def search_restaurants_tool(
    city: str | None = None,
    restaurant_name: str | None = None,
    dish_name: str | None = None,
    cuisine: str | None = None,
    max_price: int | None = None,
    min_rating: float = 0,
    veg_type: Literal["veg", "egg", "nonveg"] | None = None,
    jain_only: bool = False,
    min_spice_level: int = 0,
    allergens: list[Allergen] | None = None,
    avoid_ingredients: list[str] | None = None,
    max_eta: int | None = None,
    max_total: int | None = None,
    quantity: int = 1,
    limit: int = 20,
) -> MCPFoodMatches:
    """Find matching dishes at open restaurants in the user's city. max_total includes all fees."""

    filters = CatalogFilters(
        city=city,
        restaurant_name=restaurant_name,
        dish_name=dish_name,
        cuisine=cuisine,
        max_price=max_price,
        min_rating=min_rating,
        veg_type=veg_type,
        jain_only=jain_only,
        min_spice_level=min_spice_level,
        allergens=allergens or [],
        avoid_ingredients=avoid_ingredients or [],
        max_eta=max_eta,
        max_total=max_total,
        quantity=quantity,
        limit=limit,
    )

    return await call_service(search_catalog, filters)


@mcp.tool(name="get_menu")
async def get_menu_tool(
    restaurant_id: str,
    veg_type: Literal["veg", "egg", "nonveg"] | None = None,
    jain_only: bool = False,
    allergens: list[Allergen] | None = None,
    max_price: int | None = None,
    max_total: int | None = None,
    quantity: int = 1,
) -> MCPFoodMatches:
    """Return matching dishes while enforcing saved dietary and allergy restrictions."""

    filters = CatalogFilters(
        veg_type=veg_type,
        jain_only=jain_only,
        allergens=allergens or [],
        max_price=max_price,
        max_total=max_total,
        quantity=quantity,
        limit=100,
    )

    return await call_service(
        search_catalog, filters, restaurant_id
    )


@mcp.tool(name="add_to_cart")
async def add_to_cart_tool(
    dish_id: str,
    quantity: int = 1,
    selected_spice_level: int | None = None,
    removed_ingredients: list[str] | None = None,
    special_instructions: str | None = None,
    max_total: int | None = None,
    allergens: list[Allergen] | None = None,
    veg_type: Literal["veg", "egg", "nonveg"] | None = None,
    jain_only: bool = False,
) -> CartAddResponse:
    """Add a dish after checking dietary restrictions, allergies, availability and price."""

    data = CartAddRequest(
        dish_id=dish_id,
        quantity=quantity,
        selected_spice_level=selected_spice_level,
        removed_ingredients=removed_ingredients or [],
        special_instructions=special_instructions,
        max_total=max_total,
        allergens=allergens or [],
        veg_type=veg_type,
        jain_only=jain_only,
    )

    return await call_service(add_to_cart, data)


@mcp.tool(name="preview_order")
async def preview_order_tool(
    max_total: int | None = None,
    allergens: list[Allergen] | None = None,
    veg_type: Literal["veg", "egg", "nonveg"] | None = None,
    jain_only: bool = False,
) -> OrderPreviewResponse:
    """Show the final cart and saved delivery address. Requires a saved address. Ask for approval."""

    return await call_service(
        preview_order, max_total, OrderRestrictions(
            allergens=allergens or [], veg_type=veg_type, jain_only=jain_only
        )
    )


@mcp.tool(name="place_order")
async def place_order_tool(
    confirmation_id: UUID,
    extra_confirmed: bool = False
) -> PlaceOrderResponse:
    """Place an order after explicit user approval. Ask again if additional confirmation is required."""

    data = PlaceOrderRequest(
        confirmation_id=confirmation_id,
        extra_confirmed=extra_confirmed
    )

    return await call_service(place_order, data)


@mcp.tool(name="track_order")
async def track_order_tool(
    order_id: UUID
) -> OrderTrackingResponse:
    """Return the customer's order status and cancellation deadline."""

    return await call_service(track_order, order_id)

@mcp.tool(name="cancel_order")
async def cancel_order_tool(
    order_id: UUID
) -> OrderTrackingResponse:
    """Cancel the customer's order during the allowed cancellation window."""

    return await call_service(cancel_order, order_id)


@mcp.tool(name="update_cart_item")
async def update_cart_item_tool(
    item_id: UUID,
    quantity: int,
    max_total: int | None = None,
    allergens: list[Allergen] | None = None,
    veg_type: Literal["veg", "egg", "nonveg"] | None = None,
    jain_only: bool = False,
) -> CartResponse:
    """Set the quantity of an existing cart item."""

    data = CartQuantityRequest(
        quantity=quantity,
        max_total=max_total,
        allergens=allergens or [], veg_type=veg_type, jain_only=jain_only,
    )

    return await call_service(update_quantity, item_id, data)


@mcp.tool(name="remove_cart_item")
async def remove_cart_item_tool(
    item_id: UUID
) -> CartResponse:
    """Remove an item from the authenticated user's cart."""

    return await call_service(remove_item, item_id)
