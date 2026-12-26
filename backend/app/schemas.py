from typing import Literal
from uuid import UUID
from datetime import datetime
from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr, model_validator


Allergen = Literal[
    "peanut",
    "tree_nut",
    "gluten",
    "dairy",
    "soy",
    "egg",
    "shellfish",
]

CANCELLATION_WINDOW_SECONDS = 15


class RestaurantResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    city: str
    cuisine: str
    lat: float
    lng: float
    rating: float
    open_hours: str
    is_open: bool
    price_band: int


class DishResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    restaurant_id: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    ingredients: list[str] | None
    removable_ingredients: list[str] | None
    customizable_spice_levels: list[int] | None
    supports_special_instructions: bool
    price: int
    prep_minutes: int
    rating: float


class FoodSearchResult(BaseModel):
    restaurant: RestaurantResponse
    dish: DishResponse
    distance_km: float
    eta_minutes: int


class ProfileInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    city: str = Field(min_length=1, max_length=100)
    address: str | None = Field(default=None, min_length=1, max_length=500)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    diet: Literal["veg", "jain", "eggetarian", "nonveg"]
    allergens: list[Allergen]
    default_budget: int = Field(alias="budget", ge=0, le=2_147_483_647)

    @model_validator(mode="after")
    def check_coordinates(self):
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("Supply latitude and longitude together")
        return self


class SignupRequest(BaseModel):
    email: EmailStr
    password: SecretStr
    profile: ProfileInput


class SignupResponse(BaseModel):
    id: UUID
    email: EmailStr


class LoginRequest(BaseModel):
    remember: bool = False
    email: EmailStr
    password: SecretStr


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"


class AccountResponse(BaseModel):
    id: UUID
    email: EmailStr | None


class OrderRestrictions(BaseModel):
    # Per-request exclusions can only tighten the saved profile.
    allergens: list[Allergen] = Field(default_factory=list)
    veg_type: Literal["veg", "egg", "nonveg"] | None = None
    jain_only: bool = False


class CartAddRequest(OrderRestrictions):
    dish_id: str = Field(min_length=1, max_length=20)
    quantity: int = Field(default=1, ge=1, le=100)
    selected_spice_level: int | None = Field(default=None, ge=0, le=5)
    removed_ingredients: list[str] = Field(default_factory=list)
    special_instructions: str | None = Field(default=None, max_length=500)
    max_total: int | None = Field(default=None, ge=0)


class PricingBreakdown(BaseModel):
    food_subtotal: int
    platform_fee: int
    gst: int
    delivery_fee: int
    distance_km: float
    total: int


class CartAddResponse(BaseModel):
    cart_id: UUID
    item_id: UUID
    dish_id: str
    quantity: int
    cart_total: int
    cart_version: int
    above_default_budget: bool
    requires_extra_confirmation: bool
    pricing: PricingBreakdown


class CartLineResponse(BaseModel):
    item_id: UUID
    guest_label: str | None = None
    dish_id: str
    dish_name: str
    restaurant_id: str
    restaurant_name: str
    quantity: int
    unit_price: int
    line_total: int
    selected_spice_level: int | None
    removed_ingredients: list[str]
    special_instructions: str | None


class CartResponse(BaseModel):
    cart_id: UUID | None
    items: list[CartLineResponse]
    cart_total: int
    cart_version: int
    above_default_budget: bool
    requires_extra_confirmation: bool
    pricing: PricingBreakdown


class CartQuantityRequest(OrderRestrictions):
    quantity: int = Field(ge=1, le=100)
    max_total: int | None = Field(default=None, ge=0)


class PreviewOrderRequest(OrderRestrictions):
    max_total: int | None = Field(default=None, ge=0)


class OrderPreviewResponse(BaseModel):
    confirmation_id: UUID
    expires_at: datetime
    cart: CartResponse
    eta_minutes: int
    delivery_city: str
    delivery_address: str
    delivery_latitude: float
    delivery_longitude: float
    location_is_estimate: bool
    cancellation_window_seconds: int = CANCELLATION_WINDOW_SECONDS


class PlaceOrderRequest(BaseModel):
    confirmation_id: UUID
    extra_confirmed: bool = False


class PlaceOrderResponse(BaseModel):
    status: Literal["PLACED", "REQUIRES_EXTRA_CONFIRMATION"]
    confirmation_id: UUID
    order_id: UUID | None = None
    receipt: CartResponse | None = None
    delivery_address: str
    delivery_city: str
    total: int
    eta_minutes: int
    placed_at: datetime | None = None
    cancel_until: datetime | None = None
    message: str


class OrderTrackingResponse(BaseModel):
    order_id: UUID
    delivery_address: str | None
    delivery_city: str
    status: Literal[
        "PLACED",
        "ACCEPTED",
        "PREPARING",
        "OUT_FOR_DELIVERY",
        "DELIVERED",
        "CANCELLED",
    ]
    total: int
    eta_minutes: int
    remaining_eta_minutes: int
    placed_at: datetime
    status_updated_at: datetime
    cancel_until: datetime
    can_cancel: bool
    cancellation_seconds_remaining: int
    delivery_started_at: datetime
    simulated_delivery_at: datetime
    simulated: bool = True


class CatalogFilters(OrderRestrictions):
    city: str | None = None
    restaurant_name: str | None = None
    dish_name: str | None = None
    cuisine: str | None = None
    max_price: int | None = Field(default=None, ge=0)
    min_rating: float = Field(default=0, ge=0, le=5)
    min_spice_level: int = Field(default=0, ge=0, le=5)
    avoid_ingredients: list[str] = Field(default_factory=list)
    max_eta: int | None = Field(default=None, ge=1)
    max_total: int | None = Field(default=None, ge=0)
    quantity: int = Field(default=1, ge=1, le=100)
    limit: int = Field(default=20, ge=1, le=100)


class MCPFoodMatch(FoodSearchResult):
    pricing: PricingBreakdown


class MCPFoodMatches(BaseModel):
    matches: list[MCPFoodMatch]
    quantity: int
    location_is_estimate: bool


class GenieChatRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    conversation_id: UUID | None = None
    message: str = Field(min_length=1, max_length=2000)
