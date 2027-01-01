import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID

import jwt
from pwdlib import PasswordHash

from app.core.config import get_settings

# Argon2id password hasher (OWASP recommended; replaces deprecated passlib)
_password_hash = PasswordHash.recommended()

# Default development/demo passwords that MUST NEVER be accepted on live production systems
KNOWN_SEED_PASSWORDS: frozenset[str] = frozenset(
    {
        "ChangeMe123!",
        "DemoPass123!",
        "Principal123!",
        "Senior123!",
        "Bursar123!",
        "Teacher123!",
        "Staff123!",
        "Parent123!",
        "BomChair123!",
        "Password123!",
    }
)


def is_blocked_seed_password(plain_password: str, environment: str | None = None) -> bool:
    """Returns True when running in production and the password is a known seed/demo default."""
    env = (environment if environment is not None else get_settings().environment).strip().lower()
    if env != "production":
        return False
    return plain_password in KNOWN_SEED_PASSWORDS


def hash_password(plain_password: str) -> str:
    return _password_hash.hash(plain_password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    return _password_hash.verify(plain_password, password_hash)


def create_access_token(
    *,
    user_id: UUID,
    is_platform_admin: bool = False,
    expires_delta: timedelta | None = None,
) -> str:
    settings = get_settings()
    now = datetime.now(UTC)
    expire = now + (expires_delta or timedelta(minutes=settings.access_token_expire_minutes))
    payload = {
        "sub": str(user_id),
        "type": "access",
        "is_platform_admin": is_platform_admin,
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict:
    settings = get_settings()
    payload = jwt.decode(
        token,
        settings.jwt_secret_key,
        algorithms=[settings.jwt_algorithm],
    )
    if payload.get("type") != "access" or "sub" not in payload:
        raise jwt.InvalidTokenError("Invalid access token payload")
    return payload


def generate_refresh_token() -> tuple[str, str]:
    """
    Returns (raw_token, sha256_hash).
    Only the hash is persisted in PostgreSQL so DB leaks cannot hijack active sessions.
    """
    raw_token = secrets.token_urlsafe(48)
    return raw_token, hash_refresh_token(raw_token)


def hash_refresh_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
