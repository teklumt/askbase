"""Database access.

Every query on tenant data goes through `tenant_tx`, which opens a transaction and tells
Postgres which tenant it belongs to. Row-level security does the filtering, so a missing
WHERE clause can't leak another tenant's rows.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from pgvector.psycopg import register_vector_async
from psycopg import AsyncConnection
from psycopg.rows import DictRow, dict_row
from psycopg_pool import AsyncConnectionPool

from askbase.config import get_settings

Conn = AsyncConnection[DictRow]


@dataclass(frozen=True)
class Identity:
    """Who a request runs as."""

    tenant_id: UUID
    user_id: UUID
    role: str  # owner | member | api_key
    tenant_name: str = ""


_pool: AsyncConnectionPool[Conn] | None = None


async def open_pool() -> None:
    global _pool
    if _pool is not None:
        return
    pool: AsyncConnectionPool[Conn] = AsyncConnectionPool(
        get_settings().database_url,
        min_size=1,
        max_size=10,
        kwargs={"row_factory": dict_row},
        configure=register_vector_async,
        open=False,
    )
    await pool.open(wait=True, timeout=30)
    _pool = pool


async def close_pool() -> None:
    global _pool
    if _pool is not None:
        await _pool.close()
        _pool = None


@asynccontextmanager
async def raw_tx() -> AsyncIterator[Conn]:
    """A transaction with no tenant. Only the auth_* functions are useful here."""
    if _pool is None:
        raise RuntimeError("database pool is not open")
    async with _pool.connection() as conn, conn.transaction():
        yield conn


@asynccontextmanager
async def tenant_tx(identity: Identity) -> AsyncIterator[Conn]:
    async with raw_tx() as conn:
        # `true` makes the setting local to this transaction, so a pooled connection
        # never carries one tenant's identity into the next request.
        await conn.execute(
            "SELECT set_config('app.tenant_id', %s, true), set_config('app.user_id', %s, true)",
            (str(identity.tenant_id), str(identity.user_id)),
        )
        yield conn


async def fetch_one(conn: Conn, query: str, params: Any = None) -> DictRow | None:
    return await (await conn.execute(query, params)).fetchone()


async def fetch_all(conn: Conn, query: str, params: Any = None) -> list[DictRow]:
    return await (await conn.execute(query, params)).fetchall()
