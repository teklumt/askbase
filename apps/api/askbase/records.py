"""What is written down about each question: messages, usage, and reusable answers."""

import hashlib
from datetime import date
from uuid import UUID

from psycopg.types.json import Jsonb

from askbase.agent.prompts import PROMPT_VERSION
from askbase.agent.schema import AgentAnswer
from askbase.config import get_settings
from askbase.db import Identity, fetch_all, fetch_one, tenant_tx
from askbase.guardrails import redact
from askbase.llm.router import LlmCall

HISTORY_MESSAGES = 6


async def open_conversation(
    identity: Identity, conversation_id: UUID | None, question: str
) -> tuple[UUID, list[tuple[str, str]]] | None:
    """Returns (id, recent messages), or None when the conversation isn't this user's."""
    async with tenant_tx(identity) as conn:
        if conversation_id is None:
            row = await fetch_one(
                conn,
                "INSERT INTO conversations (tenant_id, user_id, title) VALUES (%s, %s, %s) "
                "RETURNING id",
                (identity.tenant_id, identity.user_id, question[:80]),
            )
        else:
            row = await fetch_one(
                conn,
                "UPDATE conversations SET updated_at = now() WHERE id = %s AND user_id = %s "
                "RETURNING id",
                (conversation_id, identity.user_id),
            )
        if row is None:
            return None
        messages = await fetch_all(
            conn,
            "SELECT role, content FROM messages WHERE conversation_id = %s ORDER BY id DESC "
            "LIMIT %s",
            (row["id"], HISTORY_MESSAGES),
        )
        await conn.execute(
            "INSERT INTO messages (tenant_id, conversation_id, role, content) "
            "VALUES (%s, %s, 'user', %s)",
            (identity.tenant_id, row["id"], question),
        )
    history = [(message["role"], message["content"]) for message in reversed(messages)]
    while history and history[0][0] != "user":
        history.pop(0)
    return row["id"], history


async def save_answer(
    identity: Identity, conversation_id: UUID, answer: AgentAnswer, trace: list[dict]
) -> None:
    async with tenant_tx(identity) as conn:
        await conn.execute(
            "INSERT INTO messages (tenant_id, conversation_id, role, content, result) "
            "VALUES (%s, %s, 'assistant', %s, %s)",
            (
                identity.tenant_id,
                conversation_id,
                answer.answer,
                Jsonb({"answer": answer.model_dump(mode="json"), "trace": trace}),
            ),
        )


async def save_calls(identity: Identity, request_id: UUID, calls: list[LlmCall]) -> None:
    if not calls:
        return
    async with tenant_tx(identity) as conn, conn.cursor() as cursor:
        await cursor.executemany(
            "INSERT INTO llm_calls (tenant_id, request_id, purpose, provider, model, "
            "input_tokens, output_tokens, cache_read_tokens, cache_write_tokens, cost_usd, "
            "latency_ms) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            [
                (
                    identity.tenant_id,
                    request_id,
                    call.purpose,
                    call.completion.provider,
                    call.completion.model,
                    call.completion.usage.input_tokens,
                    call.completion.usage.output_tokens,
                    call.completion.usage.cache_read_tokens,
                    call.completion.usage.cache_write_tokens,
                    call.cost_usd,
                    call.latency_ms,
                )
                for call in calls
            ],
        )


async def save_request(identity: Identity, question: str, answer: AgentAnswer) -> None:
    async with tenant_tx(identity) as conn:
        await conn.execute(
            "INSERT INTO requests (id, tenant_id, user_id, question, status, model, verified, "
            "cached, input_tokens, output_tokens, cost_usd, latency_ms) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (
                answer.request_id,
                identity.tenant_id,
                identity.user_id,
                redact(question)[:500],
                answer.status,
                answer.model,
                answer.verified,
                answer.cached,
                answer.input_tokens,
                answer.output_tokens,
                answer.cost_usd,
                answer.latency_ms,
            ),
        )


# --- response cache -----------------------------------------------------------


async def cache_key(identity: Identity, question: str, model: str) -> str:
    """Taken before the agent starts. If a document changes while it works, the answer is
    stored under the old version and never served."""
    async with tenant_tx(identity) as conn:
        row = await fetch_one(conn, "SELECT kb_version FROM tenants")
    parts = [
        " ".join(question.lower().split()).rstrip("?!. "),
        model,
        PROMPT_VERSION,
        get_settings().reranker,
        str(row["kb_version"] if row else 0),
        date.today().isoformat(),  # answers can depend on the date
    ]
    return hashlib.sha256("\n".join(parts).encode()).hexdigest()


async def cached_answer(identity: Identity, key: str) -> AgentAnswer | None:
    async with tenant_tx(identity) as conn:
        row = await fetch_one(
            conn,
            "SELECT result FROM response_cache WHERE key = %s AND expires_at > now()",
            (key,),
        )
    return AgentAnswer.model_validate(row["result"]) if row else None


def can_cache(answer: AgentAnswer, tools_used: list[str]) -> bool:
    """Only checked answers from documents and the catalog. Orders change on their own."""
    return (
        answer.status == "answered"
        and answer.verified
        and answer.pending_action is None
        and not {"get_order", "create_ticket"} & set(tools_used)
    )


async def store_in_cache(identity: Identity, key: str, answer: AgentAnswer) -> None:
    async with tenant_tx(identity) as conn:
        await conn.execute("DELETE FROM response_cache WHERE expires_at <= now()")
        await conn.execute(
            "INSERT INTO response_cache (tenant_id, key, result, expires_at) "
            "VALUES (%s, %s, %s, now() + interval '24 hours') "
            "ON CONFLICT (tenant_id, key) DO UPDATE SET result = excluded.result, "
            "expires_at = excluded.expires_at",
            (identity.tenant_id, key, Jsonb(answer.model_dump(mode="json"))),
        )
