import json
import logging
import time
from collections.abc import AsyncIterator
from typing import Any
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from askbase import records
from askbase.agent.loop import AgentInput, run_agent
from askbase.agent.schema import AgentAnswer
from askbase.agent.tools import Toolbox
from askbase.auth import User
from askbase.config import get_settings
from askbase.db import Identity, fetch_all, fetch_one, tenant_tx
from askbase.limits import LimitReached, check_budget, check_rate
from askbase.llm.base import ProviderError
from askbase.llm.router import LlmCall, LlmRouter

log = logging.getLogger(__name__)
router = APIRouter(tags=["chat"])


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    conversation_id: UUID | None = None


def _sse(event: dict[str, Any]) -> str:
    return f"data: {json.dumps(event, default=str)}\n\n"


@router.post("/chat")
async def chat(body: ChatRequest, user: User, request: Request) -> StreamingResponse:
    question = body.question.replace("\x00", "").strip()
    if not question:
        raise HTTPException(422, "Type a question first.")
    try:
        await check_rate(user)
        await check_budget(user)
    except LimitReached as error:
        raise HTTPException(429, str(error)) from error
    opened = await records.open_conversation(user, body.conversation_id, question)
    if opened is None:
        raise HTTPException(404, "This conversation doesn't exist.")
    conversation_id, history = opened
    events = _events(request.app.state.llm, user, question, conversation_id, history)
    return StreamingResponse(
        events,
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


async def _events(
    llm: LlmRouter,
    user: Identity,
    question: str,
    conversation_id: UUID,
    history: list[tuple[str, str]],
) -> AsyncIterator[str]:
    yield _sse({"type": "start", "conversation_id": conversation_id})
    started = time.perf_counter()
    trace: list[dict[str, Any]] = []

    # Follow-up questions depend on the conversation, so only first questions are reused.
    key = await records.cache_key(user, question, llm.main_model) if not history else None
    if key and (hit := await records.cached_answer(user, key)):
        answer = hit.model_copy(
            update={
                "request_id": uuid4(),
                "cached": True,
                "input_tokens": 0,
                "output_tokens": 0,
                "cost_usd": 0.0,
                "latency_ms": round((time.perf_counter() - started) * 1000),
            }
        )
        step = {
            "type": "step",
            "kind": "cache",
            "label": "Reuse a checked answer to the same question",
            "ms": answer.latency_ms,
        }
        await records.save_request(user, question, answer)
        await records.save_answer(user, conversation_id, answer, [step])
        yield _sse(step)
        yield _sse({"type": "result", "result": answer.model_dump(mode="json")})
        return

    agent_input = AgentInput(identity=user, question=question, history=history)

    async def on_done(answer: AgentAnswer | None, calls: list[LlmCall], toolbox: Toolbox) -> None:
        # Spend is recorded even when the run failed halfway.
        await records.save_calls(user, agent_input.request_id, calls)
        if answer is None:
            return
        await records.save_request(user, question, answer)
        await records.save_answer(user, conversation_id, answer, trace)
        if key and records.can_cache(answer, toolbox.used):
            await records.store_in_cache(user, key, answer)

    try:
        async for event in run_agent(
            llm, agent_input, lambda: check_budget(user), on_done, trace.append
        ):
            yield _sse(event)
    except LimitReached as error:
        yield _sse({"type": "error", "message": str(error)})
    except ProviderError:
        yield _sse(
            {"type": "error", "message": "The AI service isn't answering. Please try again."}
        )
    except Exception:
        log.exception("chat request %s failed", agent_input.request_id)
        yield _sse({"type": "error", "message": "Something went wrong. Please try again."})


@router.get("/conversations")
async def list_conversations(user: User) -> list[dict]:
    # Everyone who opens the public demo is the same user, so for them there is no list.
    # Otherwise each visitor could read what the others asked.
    async with tenant_tx(user) as conn:
        return await fetch_all(
            conn,
            "SELECT c.id, c.title, c.updated_at FROM conversations c "
            "JOIN users u ON u.id = c.user_id WHERE c.user_id = %s AND u.email <> %s "
            "ORDER BY c.updated_at DESC LIMIT 30",
            (user.user_id, get_settings().demo_member_email),
        )


@router.get("/conversations/{conversation_id}")
async def read_conversation(conversation_id: UUID, user: User) -> list[dict]:
    async with tenant_tx(user) as conn:
        owned = await fetch_one(
            conn,
            "SELECT 1 FROM conversations WHERE id = %s AND user_id = %s",
            (conversation_id, user.user_id),
        )
        if owned is None:
            raise HTTPException(404, "This conversation doesn't exist.")
        messages = await fetch_all(
            conn,
            "SELECT id, role, content, result FROM messages WHERE conversation_id = %s ORDER BY id",
            (conversation_id,),
        )
        # A ticket may have been confirmed or dismissed since the answer was saved.
        for message in messages:
            action = ((message["result"] or {}).get("answer") or {}).get("pending_action")
            if action:
                row = await fetch_one(
                    conn,
                    "SELECT p.status, t.number FROM pending_actions p "
                    "LEFT JOIN tickets t ON t.id = p.ticket_id WHERE p.id = %s",
                    (action["id"],),
                )
                action["state"] = row["status"] if row else "dismissed"
                action["ticket_number"] = row["number"] if row else None
    return messages


@router.post("/actions/{action_id}/confirm")
async def confirm_action(action_id: UUID, user: User) -> dict[str, Any]:
    async with tenant_tx(user) as conn:
        # The status check and the change are one statement, so a double click makes one ticket.
        action = await fetch_one(
            conn,
            "UPDATE pending_actions SET status = 'confirmed' "
            "WHERE id = %s AND user_id = %s AND status = 'pending' RETURNING payload",
            (action_id, user.user_id),
        )
        if action is None:
            raise HTTPException(409, "This ticket was already handled.")
        payload = action["payload"]
        ticket = await fetch_one(
            conn,
            "INSERT INTO tickets (tenant_id, summary, priority, created_by) "
            "VALUES (%s, %s, %s, %s) RETURNING id, number",
            (user.tenant_id, payload["summary"], payload["priority"], user.user_id),
        )
        assert ticket
        await conn.execute(
            "UPDATE pending_actions SET ticket_id = %s WHERE id = %s", (ticket["id"], action_id)
        )
    return {"ticket_number": ticket["number"]}


@router.post("/actions/{action_id}/dismiss", status_code=204)
async def dismiss_action(action_id: UUID, user: User) -> None:
    async with tenant_tx(user) as conn:
        await conn.execute(
            "UPDATE pending_actions SET status = 'dismissed' "
            "WHERE id = %s AND user_id = %s AND status = 'pending'",
            (action_id, user.user_id),
        )
