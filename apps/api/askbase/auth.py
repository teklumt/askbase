import asyncio
import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from typing import Annotated
from uuid import UUID

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from askbase.config import get_settings
from askbase.db import Identity, fetch_one, raw_tx, tenant_tx

API_KEY_PREFIX = "ask_"
_hasher = PasswordHasher()
_bearer = HTTPBearer(auto_error=False)
# Verified when the email is unknown, so both failures take the same time.
_DUMMY_HASH = _hasher.hash(secrets.token_hex(16))


async def hash_password(password: str) -> str:
    return await asyncio.to_thread(_hasher.hash, password)


async def verify_password(password: str, password_hash: str | None) -> bool:
    try:
        await asyncio.to_thread(_hasher.verify, password_hash or _DUMMY_HASH, password)
    except (VerifyMismatchError, InvalidHashError):
        return False
    return password_hash is not None


def issue_token(user_id: UUID, tenant_id: UUID) -> str:
    settings = get_settings()
    now = datetime.now(UTC)
    claims = {
        "sub": str(user_id),
        "tid": str(tenant_id),
        "iat": now,
        "exp": now + timedelta(hours=settings.jwt_ttl_hours),
    }
    return jwt.encode(claims, settings.jwt_secret, algorithm="HS256")


def new_api_key() -> tuple[str, str, str]:
    """Returns (key, display prefix, hash). Only the hash is stored."""
    key = API_KEY_PREFIX + secrets.token_urlsafe(32)
    return key, key[:10], hash_api_key(key)


def hash_api_key(key: str) -> str:
    # The key has 256 bits of entropy, so a plain fast hash is enough.
    return hashlib.sha256(key.encode()).hexdigest()


async def _identity_from_token(token: str) -> Identity | None:
    try:
        claims = jwt.decode(
            token,
            get_settings().jwt_secret,
            algorithms=["HS256"],
            options={"require": ["exp", "sub", "tid"]},
        )
        candidate = Identity(UUID(claims["tid"]), UUID(claims["sub"]), "member")
    except (jwt.InvalidTokenError, ValueError):
        return None
    # The role is read from the database each time, so removing a member takes effect
    # at once instead of when their token expires.
    async with tenant_tx(candidate) as conn:
        row = await fetch_one(
            conn,
            "SELECT m.role, t.name FROM memberships m JOIN tenants t ON t.id = m.tenant_id "
            "WHERE m.user_id = %s",
            (candidate.user_id,),
        )
    if row is None:
        return None
    return Identity(candidate.tenant_id, candidate.user_id, row["role"], row["name"])


async def _identity_from_api_key(key: str) -> Identity | None:
    async with raw_tx() as conn:
        row = await fetch_one(conn, "SELECT * FROM auth_find_api_key(%s)", (hash_api_key(key),))
    if row is None:
        return None
    return Identity(row["tenant_id"], row["created_by"], "api_key", row["tenant_name"])


async def any_identity(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> Identity:
    """A signed-in user or an API key. Used only by the read-only tool endpoints."""
    if credentials is None:
        raise HTTPException(401, "Sign in to continue.")
    token = credentials.credentials
    lookup = _identity_from_api_key if token.startswith(API_KEY_PREFIX) else _identity_from_token
    identity = await lookup(token)
    if identity is None:
        raise HTTPException(401, "Your session or API key is no longer valid.")
    return identity


async def current_user(identity: Annotated[Identity, Depends(any_identity)]) -> Identity:
    if identity.role == "api_key":
        raise HTTPException(403, "API keys can only call the read-only tools.")
    return identity


async def current_owner(identity: Annotated[Identity, Depends(current_user)]) -> Identity:
    if identity.role != "owner":
        raise HTTPException(403, "Only an owner can do this.")
    return identity


AnyIdentity = Annotated[Identity, Depends(any_identity)]
User = Annotated[Identity, Depends(current_user)]
Owner = Annotated[Identity, Depends(current_owner)]
