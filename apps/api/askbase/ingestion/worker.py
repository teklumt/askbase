"""Background worker. Run with `arq askbase.ingestion.worker.WorkerSettings`."""

from typing import Any
from uuid import UUID

from arq import create_pool
from arq.connections import ArqRedis, RedisSettings

from askbase import db
from askbase.config import get_settings
from askbase.db import Identity
from askbase.guardrails import configure_logging
from askbase.ingestion.service import process

_queue: ArqRedis | None = None


async def enqueue(identity: Identity, document_id: UUID) -> None:
    global _queue
    if _queue is None:
        _queue = await create_pool(RedisSettings.from_dsn(get_settings().redis_url))
    await _queue.enqueue_job(
        "ingest_document", str(identity.tenant_id), str(identity.user_id), str(document_id)
    )


async def close_queue() -> None:
    global _queue
    if _queue is not None:
        await _queue.aclose()
        _queue = None


async def ingest_document(ctx: dict[str, Any], tenant: str, user: str, document: str) -> str:
    # The job runs as the tenant that queued it, so row-level security applies here too.
    return await process(Identity(UUID(tenant), UUID(user), "owner"), UUID(document))


async def startup(ctx: dict[str, Any]) -> None:
    configure_logging()
    await db.open_pool()


async def shutdown(ctx: dict[str, Any]) -> None:
    await db.close_pool()


class WorkerSettings:
    functions = [ingest_document]
    on_startup = startup
    on_shutdown = shutdown
    redis_settings = RedisSettings.from_dsn(get_settings().redis_url)
    max_jobs = 4
    job_timeout = 300
