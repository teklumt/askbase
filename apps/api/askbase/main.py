from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, nullcontext

from fastapi import FastAPI

from askbase import cache, db
from askbase.agent.loop import drain
from askbase.config import get_settings
from askbase.guardrails import configure_logging
from askbase.ingestion.worker import close_queue, embedded_worker
from askbase.llm.router import LlmRouter
from askbase.routes import auth, chat, documents, tools, usage


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    configure_logging()
    get_settings().check_production()
    app.state.llm = LlmRouter.from_settings()
    await db.open_pool()
    async with embedded_worker() if get_settings().embedded_worker else nullcontext():
        yield
    await drain()
    await app.state.llm.close()
    await close_queue()
    await cache.close_redis()
    await db.close_pool()


app = FastAPI(title="Askbase API", version="0.1.0", lifespan=lifespan)
for module in (auth, chat, documents, tools, usage):
    app.include_router(module.router)


@app.get("/health", tags=["health"])
async def health() -> dict[str, str]:
    async with db.raw_tx() as conn:
        await conn.execute("SELECT 1")
    return {"status": "ok"}
