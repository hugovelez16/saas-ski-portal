"""Lectura de un usuario en la API v2 (`/api/v2/users/{id}`): PA o manager de su empresa activa."""

from uuid import UUID

import auth
import models
from database import get_db
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from routers import deps
from routers.v2 import deps as v2_deps
from routers.v2 import user_schemas

router = APIRouter(prefix="/users", tags=["v2-users"])


@router.get("/{user_id}", response_model=user_schemas.UserOut)
async def read_user(
    user_id: UUID,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(auth.get_verified_user),
    use_case=Depends(v2_deps.get_get_user_use_case),
):
    user = await use_case.execute(
        user_id=str(user_id), actor_can_manage=deps.manages_user(db, current_user, user_id)
    )
    return user_schemas.user_out(user)
