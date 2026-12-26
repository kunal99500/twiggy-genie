from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User
from app.schemas import CartAddRequest, CartAddResponse, CartResponse, CartQuantityRequest
from app.security import get_current_user
from app.services.cart import add_to_cart, view_cart, update_quantity, remove_item


router = APIRouter(prefix="/api/cart", tags=["Cart"])


@router.post("/items", response_model=CartAddResponse)
def add_item(
    data: CartAddRequest,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    result = add_to_cart(db, user.id, data)

    db.commit()

    return result

@router.get("", response_model=CartResponse)
def get_cart(
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    return view_cart(db, user.id)


@router.patch("/items/{item_id}", response_model=CartResponse)
def edit_cart_item(
    item_id: UUID,
    data: CartQuantityRequest,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    result = update_quantity(db, user.id, item_id, data)

    db.commit()

    return result


@router.delete("/items/{item_id}", response_model=CartResponse)
def delete_cart_item(
    item_id: UUID,
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
):
    result = remove_item(db, user.id, item_id)

    db.commit()

    return result