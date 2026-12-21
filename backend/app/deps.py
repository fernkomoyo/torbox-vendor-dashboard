from __future__ import annotations

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import Settings, get_settings
from app.schemas import AdminUser
from app.services.aiostreams import AIOStreamsClient
from app.services.auth import AuthenticationError, decode_access_token
from app.services.crypto import CryptoConfigurationError, TokenCipher
from app.services.stremio import StremioClient
from app.services.torbox_vendor import TorBoxVendorClient

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_admin(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    settings: Settings = Depends(get_settings),
) -> AdminUser:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        return decode_access_token(credentials.credentials, settings)
    except AuthenticationError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


def get_torbox_client(request: Request) -> TorBoxVendorClient:
    return request.app.state.torbox_client


def get_aiostreams_client(request: Request) -> AIOStreamsClient:
    return request.app.state.aiostreams_client


def get_stremio_client(request: Request) -> StremioClient:
    return request.app.state.stremio_client


def get_token_cipher(settings: Settings = Depends(get_settings)) -> TokenCipher:
    try:
        return TokenCipher(settings.fernet_encryption_key)
    except CryptoConfigurationError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(exc),
        ) from exc


def get_optional_token_cipher(settings: Settings = Depends(get_settings)) -> TokenCipher | None:
    if not settings.fernet_encryption_key.strip():
        return None
    return TokenCipher(settings.fernet_encryption_key)
