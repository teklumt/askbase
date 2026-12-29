import re
import secrets
from typing import Literal

from fastapi import APIRouter, HTTPException
from psycopg import errors
from pydantic import BaseModel, EmailStr, Field

from askbase.auth import (
    Owner,
    User,
    hash_password,
    issue_token,
    new_api_key,
    verify_password,
)
from askbase.cache import hit_limit
from askbase.config import get_settings
from askbase.db import fetch_all, fetch_one, raw_tx, tenant_tx

router = APIRouter(tags=["auth"])


class Login(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=200)


class Signup(BaseModel):
    email: EmailStr
    password: str = Field(min_length=10, max_length=200)
    name: str = Field(min_length=1, max_length=80)
    organization: str = Field(min_length=1, max_length=80)


class Session(BaseModel):
    token: str
    name: str
    email: str
    role: str
    organization: str


class NewMember(BaseModel):
    email: EmailStr
    name: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=10, max_length=200)
    role: Literal["owner", "member"] = "member"


class NewApiKey(BaseModel):
    name: str = Field(min_length=1, max_length=60)


@router.post("/auth/login")
async def login(body: Login) -> Session:
    if await hit_limit(f"login:{body.email.lower()}", 30):
        raise HTTPException(429, "Too many sign-in attempts. Try again in a minute.")
    async with raw_tx() as conn:
        row = await fetch_one(conn, "SELECT * FROM auth_find_login(%s) LIMIT 1", (body.email,))
    if not await verify_password(body.password, row["password_hash"] if row else None) or not row:
        raise HTTPException(401, "That email and password don't match.")
    return Session(
        token=issue_token(row["user_id"], row["tenant_id"]),
        name=row["name"],
        email=body.email,
        role=row["role"],
        organization=row["tenant_name"],
    )


@router.post("/auth/signup", status_code=201)
async def signup(body: Signup) -> Session:
    settings = get_settings()
    if not settings.allow_signup:
        raise HTTPException(403, "Sign-up is turned off here. Use the demo login instead.")
    slug = re.sub(r"[^a-z0-9]+", "-", body.organization.lower()).strip("-") or "org"
    try:
        async with raw_tx() as conn:
            await conn.execute(
                "SELECT auth_create_org(%s, %s, %s, %s, %s, %s)",
                (
                    body.email,
                    body.name,
                    await hash_password(body.password),
                    body.organization,
                    f"{slug}-{secrets.token_hex(3)}",
                    settings.default_monthly_token_budget,
                ),
            )
    except errors.UniqueViolation as error:
        raise HTTPException(409, "An account with that email already exists.") from error
    return await login(Login(email=body.email, password=body.password))


@router.get("/me")
async def me(user: User) -> dict[str, str]:
    return {"role": user.role, "organization": user.tenant_name}


@router.get("/members")
async def list_members(owner: Owner) -> list[dict]:
    async with tenant_tx(owner) as conn:
        return await fetch_all(
            conn,
            "SELECT u.id, u.name, u.email, m.role FROM memberships m "
            "JOIN users u ON u.id = m.user_id ORDER BY m.created_at",
        )


@router.post("/members", status_code=201)
async def add_member(body: NewMember, owner: Owner) -> dict[str, str]:
    try:
        async with tenant_tx(owner) as conn:
            await conn.execute(
                "SELECT auth_add_member(%s, %s, %s, %s)",
                (body.email, body.name, await hash_password(body.password), body.role),
            )
    except errors.UniqueViolation as error:
        raise HTTPException(409, "An account with that email already exists.") from error
    return {"status": "added"}


@router.get("/api-keys")
async def list_api_keys(owner: Owner) -> list[dict]:
    async with tenant_tx(owner) as conn:
        return await fetch_all(
            conn,
            "SELECT id, name, prefix, created_at, last_used_at FROM api_keys "
            "WHERE revoked_at IS NULL ORDER BY created_at DESC",
        )


@router.post("/api-keys", status_code=201)
async def create_api_key(body: NewApiKey, owner: Owner) -> dict[str, str]:
    key, prefix, key_hash = new_api_key()
    async with tenant_tx(owner) as conn:
        await conn.execute(
            "INSERT INTO api_keys (tenant_id, name, prefix, key_hash, created_by) "
            "VALUES (%s, %s, %s, %s, %s)",
            (owner.tenant_id, body.name, prefix, key_hash, owner.user_id),
        )
    return {"key": key}  # shown once


@router.delete("/api-keys/{key_id}", status_code=204)
async def revoke_api_key(key_id: str, owner: Owner) -> None:
    async with tenant_tx(owner) as conn:
        await conn.execute("UPDATE api_keys SET revoked_at = now() WHERE id::text = %s", (key_id,))
