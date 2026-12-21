"""Security helpers: Argon2 password hashing, PyJWT tokens, API keys, bootstrap, and RBAC."""

from __future__ import annotations

import hashlib
import hmac
import os
import secrets
from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Depends, HTTPException, Security, status
from fastapi.security import APIKeyHeader, OAuth2PasswordBearer
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from sydrel.server.db import ApiKey, SystemBootstrapLock, User

_MIN_SECRET_LEN = 32

_WEAK_SECRETS = {
    "",
    "change-me-in-production",
    "change-me-before-deploying-to-production",
    "ml-drift-super-secret-key-change-in-prod-2024",
    "test-secret-key",
}

_hasher = PasswordHasher()
_oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login", auto_error=False)
_api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)
_DEV_EPHEMERAL_SECRET = secrets.token_hex(32)


def is_strong_secret(value: str | None) -> bool:
    """Verify secret meets minimum length and is not a known placeholder."""
    if not value:
        return False
    return value not in _WEAK_SECRETS and len(value) >= _MIN_SECRET_LEN


def resolve_secret_key() -> str:
    env = os.getenv("SYDREL_ENV", os.getenv("APP_ENV", "development")).lower()
    raw = os.getenv("SYDREL_SECRET_KEY") or os.getenv("SECRET_KEY") or ""
    if env == "production":
        if not is_strong_secret(raw):
            raise RuntimeError(
                "SYDREL_SECRET_KEY must be set to a strong (>=32 char) secret in production."
            )
        return raw
    return raw if is_strong_secret(raw) else _DEV_EPHEMERAL_SECRET


def resolve_bootstrap_token(override: str | None = None) -> str | None:
    """Return configured admin bootstrap token only if it meets strength requirements."""
    raw = override if override is not None else (os.getenv("SYDREL_ADMIN_BOOTSTRAP_TOKEN") or "")
    if not is_strong_secret(raw):
        return None
    return raw


def hash_password(plain: str) -> str:
    return _hasher.hash(plain)


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return _hasher.verify(hashed, plain)
    except VerifyMismatchError:
        return False


def create_access_token(
    user_id: int,
    role: str,
    secret_key: str,
    expires_minutes: int = 1440,
) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "role": role,
        "iat": now,
        "exp": now + timedelta(minutes=expires_minutes),
    }
    return jwt.encode(payload, secret_key, algorithm="HS256")


def decode_access_token(token: str, secret_key: str) -> dict | None:
    try:
        return jwt.decode(token, secret_key, algorithms=["HS256"])
    except jwt.PyJWTError:
        return None


def generate_api_key() -> tuple[str, str, str]:
    """Generate a server-issued API key using 256 bits of randomness."""
    raw = "syd_" + secrets.token_urlsafe(32)
    return raw, hash_api_key(raw), raw[:12]


def hash_api_key(raw: str) -> str:
    """Hash a high-entropy API token for database lookup.

    SHA-256 is used for server-generated random API tokens,
    not human-chosen passwords. Passwords use Argon2.
    """
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def bootstrap_admin_user(
    db: Session,
    *,
    username: str,
    email: str,
    password: str,
) -> User:
    """
    Atomically create the initial admin user using SystemBootstrapLock PK constraint
    to prevent concurrent bootstrap race conditions.
    """
    if db.query(User).filter(User.role == "admin").first() is not None:
        raise HTTPException(status_code=409, detail="Administrator has already been bootstrapped.")
    if (
        db.query(User).filter((User.username == username) | (User.email == email)).first()
        is not None
    ):
        raise HTTPException(status_code=400, detail="Username or email already registered.")

    lock = SystemBootstrapLock(lock_name="admin_bootstrap", bootstrapped_by_username=username)
    db.add(lock)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=409, detail="Administrator bootstrap already completed."
        ) from exc

    admin = User(
        username=username,
        email=email,
        hashed_password=hash_password(password),
        role="admin",
        is_active=True,
    )
    db.add(admin)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Administrator bootstrap conflict.") from exc
    db.refresh(admin)
    return admin


def verify_bootstrap_token(provided: str | None, expected: str | None) -> None:
    """Fail-closed constant-time check for SYDREL_ADMIN_BOOTSTRAP_TOKEN."""
    if not expected:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Admin bootstrap is disabled: SYDREL_ADMIN_BOOTSTRAP_TOKEN is not configured or too weak.",
        )
    if not provided or not hmac.compare_digest(provided, expected):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid admin bootstrap token.",
        )


def build_auth_dependencies(get_db_dep, secret_key: str):
    """Build FastAPI auth dependencies bound to the app's DB & secret key."""

    def get_current_user_or_key(
        token: str | None = Depends(_oauth2_scheme),
        api_key: str | None = Security(_api_key_header),
        db: Session = Depends(get_db_dep),
    ) -> User:
        if token:
            payload = decode_access_token(token, secret_key)
            if payload and payload.get("sub"):
                try:
                    uid = int(payload["sub"])
                except (ValueError, TypeError):
                    uid = -1
                if uid > 0:
                    user = db.query(User).filter(User.id == uid, User.is_active.is_(True)).first()
                    if user:
                        return user

        if api_key:
            key_hash = hash_api_key(api_key)
            key_obj = (
                db.query(ApiKey)
                .filter(ApiKey.key_hash == key_hash, ApiKey.is_active.is_(True))
                .first()
            )
            if key_obj:
                user = (
                    db.query(User)
                    .filter(User.id == key_obj.user_id, User.is_active.is_(True))
                    .first()
                )
                if user:
                    db.query(ApiKey).filter(ApiKey.id == key_obj.id).update(
                        {
                            "last_used": datetime.now(timezone.utc),
                            "request_count": ApiKey.request_count + 1,
                        }
                    )
                    db.commit()
                    return user

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Provide a valid Bearer token or X-API-Key.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    def require_admin(user: User = Depends(get_current_user_or_key)) -> User:
        if user.role != "admin":
            raise HTTPException(status_code=403, detail="Admin role required.")
        return user

    def require_writer(user: User = Depends(get_current_user_or_key)) -> User:
        if user.role not in ("admin", "analyst"):
            raise HTTPException(
                status_code=403, detail="Write permission required (analyst or admin)."
            )
        return user

    return get_current_user_or_key, require_admin, require_writer
