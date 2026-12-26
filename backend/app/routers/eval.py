from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User, UserProfile
from app.schemas import ProfileInput
from app.security import issue_access_token


router = APIRouter(prefix="/api/eval", tags=["Evaluation"])


class EvalTokenResponse(BaseModel):
    token: str


@router.post("/token", response_model=EvalTokenResponse)
def create_eval_token(profile: ProfileInput, db: Annotated[Session, Depends(get_db)]):
    with db.begin():
        user = User(profile=UserProfile(**profile.model_dump()))
        db.add(user)
        db.flush()
        token = issue_access_token(user.id)

    return EvalTokenResponse(token=token)