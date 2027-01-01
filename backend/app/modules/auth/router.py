from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.modules.auth.models import User
from app.modules.auth.schemas import AuthResponse, LoginRequest, MeResponse, UserProfile
from app.modules.auth.service import (
    authenticate_user,
    get_user_memberships,
    revoke_refresh_token,
    rotate_refresh_token,
)

router = APIRouter(prefix="/auth", tags=["Auth"])


@router.post("/login", response_model=AuthResponse)
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> AuthResponse:
    return await authenticate_user(
        db=db,
        identifier=payload.identifier or "",
        password=payload.password,
        response=response,
        user_agent=request.headers.get("user-agent"),
    )


@router.post("/refresh", response_model=AuthResponse)
async def refresh_session(
    request: Request,
    response: Response,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> AuthResponse:
    settings = get_settings()
    raw_token = request.cookies.get(settings.refresh_cookie_name)
    return await rotate_refresh_token(
        db=db,
        raw_refresh_token=raw_token,
        response=response,
        user_agent=request.headers.get("user-agent"),
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    request: Request,
    response: Response,
    db: Annotated[AsyncSession, Depends(get_db)],
) -> None:
    settings = get_settings()
    raw_token = request.cookies.get(settings.refresh_cookie_name)
    await revoke_refresh_token(db=db, raw_refresh_token=raw_token, response=response)


@router.get("/me", response_model=MeResponse)
async def me(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> MeResponse:
    memberships = await get_user_memberships(db, current_user)
    return MeResponse(
        user=UserProfile.model_validate(current_user),
        memberships=memberships,
    )
