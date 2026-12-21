from __future__ import annotations

import hmac
from datetime import datetime, timedelta, timezone

import jwt
from pwdlib import PasswordHash

from app.config import Settings
from app.schemas import AdminUser

password_hasher = PasswordHash.recommended()


class AuthenticationError(Exception):
    """Raised when admin credentials or bearer JWT are invalid."""


def verify_admin_credentials(email: str, password: str, settings: Settings) -> bool:
    configured_email = settings.admin_email.strip().lower()
    if not configured_email:
        return False
    if not hmac.compare_digest(email.strip().lower(), configured_email):
        return False

    if settings.admin_password_hash:
        try:
            return password_hasher.verify(password, settings.admin_password_hash)
        except Exception:
            return False

    if not settings.admin_password:
        return False

    return hmac.compare_digest(password, settings.admin_password)


def hash_password(password: str) -> str:
    return password_hasher.hash(password)


def create_access_token(email: str, settings: Settings) -> tuple[str, int]:
    expires_delta = timedelta(minutes=settings.jwt_expire_minutes)
    now = datetime.now(timezone.utc)
    expire = now + expires_delta
    payload = {
        "sub": email,
        "email": email,
        "role": "admin",
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
        "iss": "torbox-vendor-dashboard",
    }
    token = jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
    return token, int(expires_delta.total_seconds())


def decode_access_token(token: str, settings: Settings) -> AdminUser:
    """Validate either a local admin JWT or (if configured) a Supabase Auth JWT."""
    # 1. Try local dashboard JWT first
    if settings.jwt_secret_key:
        try:
            payload = jwt.decode(
                token,
                settings.jwt_secret_key,
                algorithms=[settings.jwt_algorithm],
                issuer="torbox-vendor-dashboard",
            )
            email = payload.get("email") or payload.get("sub")
            if email and (
                not settings.admin_email
                or hmac.compare_digest(
                    str(email).strip().lower(), settings.admin_email.strip().lower()
                )
            ):
                return AdminUser(email=str(email), auth_provider="local_jwt")
        except jwt.InvalidTokenError:
            pass

    # 2. Fallback to Supabase JWT if SUPABASE_JWT_SECRET is configured
    if settings.supabase_jwt_secret:
        try:
            payload = jwt.decode(
                token,
                settings.supabase_jwt_secret,
                algorithms=["HS256"],
                audience=settings.supabase_jwt_audience,
            )
            email = payload.get("email") or payload.get("sub")
            if email:
                # Restrict to configured admin_email if set, preventing arbitrary Supabase signups
                if settings.admin_email and not hmac.compare_digest(
                    str(email).strip().lower(), settings.admin_email.strip().lower()
                ):
                    raise AuthenticationError("Supabase user is not authorized as dashboard admin.")
                return AdminUser(email=str(email), auth_provider="supabase_jwt")
        except jwt.InvalidTokenError as exc:
            raise AuthenticationError("Invalid or expired authentication token.") from exc

    raise AuthenticationError("Invalid or expired authentication token.")
