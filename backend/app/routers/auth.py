from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from app.config import Settings, get_settings
from app.deps import get_current_admin
from app.schemas import AdminUser, LoginRequest, TokenResponse
from app.services.auth import create_access_token, verify_admin_credentials

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login", response_model=TokenResponse)
async def login(
    payload: LoginRequest,
    settings: Settings = Depends(get_settings),
) -> TokenResponse:
    if not verify_admin_credentials(payload.email, payload.password, settings):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid admin email or password.",
        )

    token, expires_in = create_access_token(settings.admin_email, settings)
    return TokenResponse(
        access_token=token,
        token_type="bearer",
        expires_in=expires_in,
        admin_email=settings.admin_email,
    )


@router.get("/me", response_model=AdminUser)
async def me(admin: AdminUser = Depends(get_current_admin)) -> AdminUser:
    return admin
