import os
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass

# Tests never call a paid API, whatever is in the developer's .env.
os.environ["LLM_PROVIDER"] = "offline"
os.environ["ANTHROPIC_API_KEY"] = ""
os.environ["OPENAI_API_KEY"] = ""
os.environ["RATE_LIMIT_PER_MINUTE"] = "1000"

import httpx
import pytest

from askbase import cache, db
from askbase.auth import issue_token
from askbase.db import Identity
from askbase.llm.router import LlmRouter
from askbase.main import app


@dataclass
class Org:
    identity: Identity
    email: str
    headers: dict[str, str]


@pytest.fixture(scope="session", autouse=True)
async def pool() -> AsyncIterator[None]:
    await db.open_pool()
    yield
    await cache.close_redis()
    await db.close_pool()


@pytest.fixture(scope="session")
async def client() -> AsyncIterator[httpx.AsyncClient]:
    app.state.llm = LlmRouter.from_settings()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http:
        yield http


async def make_org(name: str) -> Org:
    """A fresh tenant with one owner. Tests create their own instead of sharing one."""
    tag = uuid.uuid4().hex[:8]
    email = f"{name}-{tag}@example.com"
    async with db.raw_tx() as conn:
        await conn.execute(
            "SELECT auth_create_org(%s, %s, 'x', %s, %s, 1000000)",
            (email, name, name, f"{name}-{tag}"),
        )
        row = await db.fetch_one(conn, "SELECT * FROM auth_find_login(%s)", (email,))
    assert row
    identity = Identity(row["tenant_id"], row["user_id"], "owner", name)
    token = issue_token(identity.user_id, identity.tenant_id)
    return Org(identity, email, {"Authorization": f"Bearer {token}"})


@pytest.fixture
async def acme() -> Org:
    return await make_org("acme")


@pytest.fixture
async def globex() -> Org:
    return await make_org("globex")
