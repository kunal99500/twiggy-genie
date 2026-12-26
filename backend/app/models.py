from sqlalchemy import CheckConstraint, ForeignKey, Integer, MetaData, Text, false,String
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from uuid import UUID, uuid4
from datetime import datetime
from sqlalchemy import DateTime, func
from sqlalchemy.dialects.postgresql import ARRAY, JSONB


class Base(DeclarativeBase):
    metadata = MetaData(schema="twiggy")



class Restaurant(Base):
    __tablename__ = "restaurants"

    id: Mapped[str] = mapped_column(primary_key=True)
    name: Mapped[str]
    city: Mapped[str] = mapped_column(index=True)
    cuisine: Mapped[str]
    description: Mapped[str]
    lat: Mapped[float]
    lng: Mapped[float]
    rating: Mapped[float]
    open_hours: Mapped[str]
    is_open: Mapped[bool]
    price_band: Mapped[int]
    dishes: Mapped[list["Dish"]] = relationship(back_populates="restaurant")




class Dish(Base):
    __tablename__ = "dishes"
    __table_args__ = (
        CheckConstraint(
            "veg_type IN ('veg', 'egg', 'nonveg')",
            name="ck_dish_diet"
        ),
        CheckConstraint(
            "spice_level BETWEEN 0 AND 5",
            name="ck_dish_spice"
        ),
        CheckConstraint(
            "price >= 0",
            name="ck_dish_price"
        ),
        CheckConstraint(
            "prep_minutes >= 0",
            name="ck_dish_prep"
        ),
        CheckConstraint(
            "rating BETWEEN 0 AND 5",
            name="ck_dish_rating"
        ),
    )

    id: Mapped[str] = mapped_column(primary_key=True)

    restaurant_id: Mapped[str] = mapped_column(
        ForeignKey("twiggy.restaurants.id"),
        index=True
    )

    name: Mapped[str]
    veg_type: Mapped[str]
    jain_friendly: Mapped[bool]
    spice_level: Mapped[int]
    allergens: Mapped[list[str]] = mapped_column(ARRAY(Text))
    ingredients: Mapped[list[str] | None] = mapped_column(
        ARRAY(Text)
    )

    removable_ingredients: Mapped[list[str] | None] = mapped_column(
        ARRAY(Text)
    )

    customizable_spice_levels: Mapped[list[int] | None] = mapped_column(
        ARRAY(Integer)
    )

    supports_special_instructions: Mapped[bool] = mapped_column(
        server_default=false()
    )
    price: Mapped[int]
    prep_minutes: Mapped[int]
    rating: Mapped[float]

    restaurant: Mapped[Restaurant] = relationship(
        back_populates="dishes"
    )


class User(Base):
    __tablename__ = "users"

    __table_args__ = (
        CheckConstraint(
            "(email IS NULL) = (password_hash IS NULL)",
            name="ck_users_credentials",
        ),
        CheckConstraint(
            "email = lower(trim(email))",
            name="ck_users_email_normalized",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    email: Mapped[str | None] = mapped_column(unique=True)
    password_hash: Mapped[str | None]
    auth_version: Mapped[int] = mapped_column(default=0, server_default="0")
    recovery_hash: Mapped[str | None] = mapped_column(String(64))
    reset_hash: Mapped[str | None] = mapped_column(String(64))
    reset_expires: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    profile: Mapped["UserProfile"] = relationship(back_populates="user")


class UserProfile(Base):
    __tablename__ = "user_profiles"

    __table_args__ = (
        CheckConstraint(
            "diet IN ('veg', 'jain', 'eggetarian', 'nonveg')",
            name="ck_profiles_diet",
        ),
        CheckConstraint("default_budget >= 0", name="ck_profiles_budget"),
        CheckConstraint(
            "(latitude IS NULL) = (longitude IS NULL)",
            name="ck_profiles_coordinate_pair",
        ),
        CheckConstraint(
            "latitude BETWEEN -90 AND 90",
            name="ck_profiles_latitude",
        ),
        CheckConstraint(
            "longitude BETWEEN -180 AND 180",
            name="ck_profiles_longitude",
        ),
    )

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("twiggy.users.id"), primary_key=True
    )
    city: Mapped[str]
    address: Mapped[str | None]
    latitude: Mapped[float | None]
    longitude: Mapped[float | None]
    diet: Mapped[str]
    allergens: Mapped[list[str]] = mapped_column(ARRAY(Text))
    default_budget: Mapped[int]

    user: Mapped[User] = relationship(back_populates="profile")


class Cart(Base):
    __tablename__ = "carts"

    __table_args__ = (
        CheckConstraint("version >= 0", name="ck_carts_version"),
    )

    id: Mapped[UUID] = mapped_column(
        primary_key=True, default=uuid4
    )

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("twiggy.users.id", ondelete="CASCADE"),
        unique=True
    )

    version: Mapped[int] = mapped_column(
        default=0, server_default="0"
    )

    items: Mapped[list["CartItem"]] = relationship(
        back_populates="cart",
        cascade="all, delete-orphan"
    )


class CartItem(Base):
    __tablename__ = "cart_items"

    __table_args__ = (
        CheckConstraint(
            "quantity BETWEEN 1 AND 100",
            name="ck_cart_items_quantity"
        ),
        CheckConstraint(
            "selected_spice_level BETWEEN 0 AND 5",
            name="ck_cart_items_spice"
        ),
    )

    id: Mapped[UUID] = mapped_column(
        primary_key=True, default=uuid4
    )

    cart_id: Mapped[UUID] = mapped_column(
        ForeignKey("twiggy.carts.id", ondelete="CASCADE"),
        index=True
    )

    dish_id: Mapped[str] = mapped_column(
        ForeignKey("twiggy.dishes.id")
    )

    quantity: Mapped[int]

    selected_spice_level: Mapped[int | None]

    removed_ingredients: Mapped[list[str]] = mapped_column(
        ARRAY(Text),
        default=list,
        server_default="{}"
    )

    special_instructions: Mapped[str | None] = mapped_column(
        String(500)
    )

    guest_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("twiggy.users.id", ondelete="SET NULL")
    )

    cart: Mapped[Cart] = relationship(back_populates="items")

    dish: Mapped[Dish] = relationship()


class OrderConfirmation(Base):
    __tablename__ = "order_confirmations"

    __table_args__ = (
        CheckConstraint(
            "cart_version >= 0",
            name="ck_confirmation_version"
        ),
        CheckConstraint(
            "total >= 0",
            name="ck_confirmation_total"
        ),
        CheckConstraint(
            "max_total >= 0",
            name="ck_confirmation_budget"
        ),
    )

    id: Mapped[UUID] = mapped_column(
        primary_key=True, default=uuid4
    )

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("twiggy.users.id"), index=True
    )

    cart_id: Mapped[UUID] = mapped_column(
        ForeignKey("twiggy.carts.id")
    )

    cart_version: Mapped[int]
    snapshot_hash: Mapped[str] = mapped_column(String(64))
    total: Mapped[int]
    max_total: Mapped[int | None]

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True)
    )

    extra_confirmation_requested_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )

    used_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )


class Order(Base):
    __tablename__ = "orders"

    __table_args__ = (
        CheckConstraint(
            "status IN ('PLACED', 'ACCEPTED', 'PREPARING', 'OUT_FOR_DELIVERY', 'DELIVERED', 'CANCELLED')",
            name="ck_orders_status"
        ),
        CheckConstraint(
            "total >= 0",
            name="ck_orders_total"
        ),
        CheckConstraint(
            "eta_minutes >= 0",
            name="ck_orders_eta"
        ),
        CheckConstraint(
            "delivery_latitude BETWEEN -90 AND 90",
            name="ck_orders_latitude"
        ),
        CheckConstraint(
            "delivery_longitude BETWEEN -180 AND 180",
            name="ck_orders_longitude"
        ),
    )

    id: Mapped[UUID] = mapped_column(
        primary_key=True, default=uuid4
    )

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("twiggy.users.id"), index=True
    )

    confirmation_id: Mapped[UUID] = mapped_column(
        ForeignKey("twiggy.order_confirmations.id"),
        unique=True
    )

    status: Mapped[str] = mapped_column(
        default="PLACED",
        server_default="PLACED"
    )

    total: Mapped[int]
    pricing_breakdown: Mapped[dict | None] = mapped_column(JSONB)
    eta_minutes: Mapped[int]

    delivery_city: Mapped[str]
    delivery_address: Mapped[str | None]
    delivery_latitude: Mapped[float]
    delivery_longitude: Mapped[float]

    placed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    status_updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    items: Mapped[list["OrderItem"]] = relationship(
        back_populates="order",
        cascade="all, delete-orphan"
    )


class OrderItem(Base):
    __tablename__ = "order_items"

    __table_args__ = (
        CheckConstraint(
            "quantity BETWEEN 1 AND 100",
            name="ck_order_items_quantity"
        ),
        CheckConstraint(
            "unit_price >= 0",
            name="ck_order_items_price"
        ),
        CheckConstraint(
            "selected_spice_level BETWEEN 0 AND 5",
            name="ck_order_items_spice"
        ),
    )

    id: Mapped[UUID] = mapped_column(
        primary_key=True, default=uuid4
    )

    order_id: Mapped[UUID] = mapped_column(
        ForeignKey("twiggy.orders.id", ondelete="CASCADE"),
        index=True
    )

    dish_id: Mapped[str] = mapped_column(
        ForeignKey("twiggy.dishes.id")
    )

    restaurant_id: Mapped[str] = mapped_column(
        ForeignKey("twiggy.restaurants.id")
    )

    dish_name: Mapped[str]
    quantity: Mapped[int]
    unit_price: Mapped[int]

    selected_spice_level: Mapped[int | None]

    removed_ingredients: Mapped[list[str]] = mapped_column(
        ARRAY(Text),
        default=list,
        server_default="{}"
    )

    special_instructions: Mapped[str | None] = mapped_column(
        String(500)
    )

    order: Mapped[Order] = relationship(
        back_populates="items"
    )


class GroupOrder(Base):
    __tablename__ = "group_orders"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    owner_id: Mapped[UUID] = mapped_column(
        ForeignKey("twiggy.users.id", ondelete="CASCADE"), index=True
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class BrowserSession(Base):
    __tablename__ = "browser_sessions"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("twiggy.users.id", ondelete="CASCADE"), index=True
    )
    secret_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class SavedAddress(Base):
    __tablename__ = "saved_addresses"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("twiggy.users.id", ondelete="CASCADE"), index=True
    )
    label: Mapped[str] = mapped_column(String(40))
    city: Mapped[str]
    address: Mapped[str]
    latitude: Mapped[float | None]
    longitude: Mapped[float | None]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
