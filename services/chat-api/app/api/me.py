"""The signed-in user."""

import uuid
from typing import Annotated, Literal

from api_common.auth import CurrentUser
from api_common.db import Session
from api_common.models import Language
from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, StringConstraints

router = APIRouter()


class Me(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    display_name: str | None
    language: Language
    role: Literal["user", "admin"]


class UpdateMe(BaseModel):
    language: Language | None = None
    display_name: (
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)] | None
    ) = None


@router.get("/me")
async def get_me(user: CurrentUser) -> Me:
    return Me.model_validate(user)


@router.patch("/me")
async def update_me(changes: UpdateMe, user: CurrentUser, session: Session) -> Me:
    for field, value in changes.model_dump(exclude_none=True).items():
        setattr(user, field, value)
    await session.commit()
    return Me.model_validate(user)
