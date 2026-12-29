from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from askbase import cache, db
from askbase.config import get_settings
from askbase.routes import auth


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    get_settings().check_production()
    await db.open_pool()
    yield
    await cache.close_redis()
    await db.close_pool()


app = FastAPI(title="Askbase API", version="0.1.0", lifespan=lifespan)
app.include_router(auth.router)


@app.get("/health", tags=["health"])
async def health() -> dict[str, str]:
    async with db.raw_tx() as conn:
        await conn.execute("SELECT 1")
    return {"status": "ok"}
