from uuid import uuid4
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from sse_starlette.sse import EventSourceResponse

from app.database import get_db
from app.models import User
from app.schemas import GenieChatRequest
from app.security import bearer, get_genie_user
from app.services.genie import profile_data, stream_genie_turn


router = APIRouter(
    prefix="/api/genie",
    tags=["Genie"]
)


@router.post("/chat")
async def chat(
    data: GenieChatRequest,
    user: Annotated[User, Depends(get_genie_user)],
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(bearer)
    ],
    db: Annotated[Session, Depends(get_db)]
):

    if credentials is None:
        raise HTTPException(
            401,
            "Authentication required"
        )

    user_id = user.id

    conversation_id = data.conversation_id or uuid4()

    token = credentials.credentials

    context = profile_data(user.profile)
    db.close()

    return EventSourceResponse(
        stream_genie_turn(
            token,
            user_id,
            conversation_id,
            data.message,
            context,
        )
    )
