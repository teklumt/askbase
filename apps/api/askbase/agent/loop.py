"""The agent: route, plan, act, verify.

`run_agent` yields events while it works. The UI turns them into the live draft and the trace
panel; the eval runner only keeps the last one.
"""

import asyncio
import json
import logging
import re
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass, field
from datetime import date
from typing import Any
from uuid import UUID, uuid4

from pydantic import ValidationError

from askbase.agent import prompts
from askbase.agent.schema import AgentAnswer, Draft, RouteDecision, Scores, json_schema
from askbase.agent.tools import TOOLS, Toolbox
from askbase.agent.verify import check_citations, check_claims, resolve_citations
from askbase.db import Identity
from askbase.llm.base import (
    AssistantMessage,
    LlmRequest,
    Message,
    ToolResults,
    UserMessage,
)
from askbase.llm.router import LlmCall, LlmRouter, LlmSession
from askbase.retrieval.search import Reranker

log = logging.getLogger(__name__)

MAX_STEPS = 8  # model turns per question, across both attempts
MAX_ATTEMPTS = 2  # the first draft and one retry
Event = dict[str, Any]


@dataclass
class AgentInput:
    identity: Identity
    question: str
    history: list[tuple[str, str]] = field(default_factory=list)  # (role, text), oldest first
    today: date = field(default_factory=date.today)
    reranker: Reranker | None = None
    request_id: UUID = field(default_factory=uuid4)


class AnswerStream:
    """Pulls the "answer" text out of JSON while the JSON is still arriving."""

    START = re.compile(r'"answer"\s*:\s*"')

    def __init__(self) -> None:
        self.raw = ""
        self.sent = 0

    def feed(self, text: str) -> str:
        self.raw += text
        match = self.START.search(self.raw)
        if not match:
            return ""
        body = self.raw[match.end() :]
        end = re.search(r'(?<!\\)(?:\\\\)*"', body)
        body = body[: end.end() - 1] if end else body
        # An escape may be cut in half at the end, so back off until it parses.
        for cut in range(len(body), max(len(body) - 7, -1), -1):
            try:
                answer = json.loads(f'"{body[:cut]}"', strict=False)
            except json.JSONDecodeError:
                continue
            # Half of an emoji's surrogate pair can't be sent yet.
            answer = answer.rstrip("".join(map(chr, range(0xD800, 0xDC00))))
            new = answer[self.sent :]
            self.sent = max(self.sent, len(answer))
            return new
        return ""


class _Run:
    def __init__(
        self,
        router: LlmRouter,
        request: AgentInput,
        before_call: Callable[[], Awaitable[None]] | None,
        emit: Callable[[Event], Awaitable[None]],
    ) -> None:
        self.request = request
        self.emit = emit
        self.main_model = router.main_model
        self.session = LlmSession(router, before_call)
        self.toolbox = Toolbox(request.identity, request.reranker, self._llm_rerank)
        self.started = time.perf_counter()

    async def step(self, kind: str, label: str, started: float, **detail: Any) -> None:
        await self.emit(
            {
                "type": "step",
                "kind": kind,
                "label": label,
                "ms": round((time.perf_counter() - started) * 1000),
                **detail,
            }
        )

    @staticmethod
    def usage(call: LlmCall) -> dict[str, Any]:
        usage = call.completion.usage
        return {
            "model": call.completion.model,
            "input_tokens": usage.input_tokens + usage.cache_read_tokens + usage.cache_write_tokens,
            "cached_tokens": usage.cache_read_tokens,
            "output_tokens": usage.output_tokens,
            "cost_usd": call.cost_usd,
        }

    def finish(self, **values: Any) -> AgentAnswer:
        usages = [call.completion.usage for call in self.session.calls]
        answering = [c for c in self.session.calls if c.purpose == "agent"] or self.session.calls
        return AgentAnswer(
            request_id=self.request.request_id,
            model=answering[-1].completion.model if answering else self.main_model,
            input_tokens=sum(u.total - u.output_tokens for u in usages),
            output_tokens=sum(u.output_tokens for u in usages),
            cost_usd=round(self.session.cost_usd, 6),
            latency_ms=round((time.perf_counter() - self.started) * 1000),
            pending_action=self.toolbox.pending_action,
            actions_taken=["ticket_prepared"] if self.toolbox.pending_action else [],
            **values,
        )

    async def _llm_rerank(self, query: str, passages: list[str]) -> list[float]:
        started = time.perf_counter()
        call = await self.session.complete(
            LlmRequest(
                purpose="rerank",
                system=prompts.RERANK,
                messages=[UserMessage(json.dumps({"query": query, "passages": passages}))],
                schema=json_schema(Scores),
                effort="low",
                max_tokens=4_000,
            )
        )
        await self.step("llm", "Rerank passages", started, **self.usage(call))
        try:
            scores = Scores.model_validate_json(call.completion.text).scores
        except ValidationError:
            scores = []
        # A malformed reply keeps the order the fusion step chose.
        return scores if len(scores) == len(passages) else [-float(i) for i in range(len(passages))]

    async def route(self) -> RouteDecision:
        started = time.perf_counter()
        transcript = "".join(f"{role}: {text}\n" for role, text in self.request.history)
        before = f"<conversation>\n{transcript}</conversation>\n\n" if transcript else ""
        call = await self.session.complete(
            LlmRequest(
                purpose="route",
                system=prompts.ROUTE,
                messages=[UserMessage(f"{before}Question: {self.request.question}")],
                schema=json_schema(RouteDecision),
                effort="low",
                max_tokens=2_000,
            )
        )
        try:
            decision = RouteDecision.model_validate_json(call.completion.text)
        except ValidationError:
            # Sorting is an optimization. If it breaks, treat the question as a real one.
            decision = RouteDecision(category="company", standalone_question=self.request.question)
        await self.step(
            "route",
            "Understand the question",
            started,
            category=decision.category,
            question=decision.standalone_question,
            **self.usage(call),
        )
        return decision

    async def answer(self) -> AgentAnswer:
        decision = await self.route()
        if decision.category == "greeting":
            return self.finish(status="greeting", answer=prompts.GREETING, confidence="high")
        if decision.category == "off_topic":
            text = prompts.OFF_TOPIC.format(company=self.request.identity.tenant_name)
            return self.finish(status="off_topic", answer=text, confidence="high")

        question = prompts.question_block(
            self.request.identity.tenant_name,
            f"{self.request.today:%A, %B %d, %Y}",
            self.request.question,
        )
        messages: list[Message] = [
            UserMessage(text) if role == "user" else AssistantMessage(text)
            for role, text in self.request.history
        ]
        messages.append(UserMessage(question))
        checked = prompts.question_block(
            self.request.identity.tenant_name,
            f"{self.request.today:%A, %B %d, %Y}",
            decision.standalone_question,
        )

        attempt = 1
        for _ in range(MAX_STEPS):
            call = await self._think(messages)
            messages.append(AssistantMessage(call.completion.text, call.completion))
            if call.completion.tool_calls:
                messages.append(await self._act(call))
                continue

            started = time.perf_counter()
            draft, problems = self._parse(call.completion.text)
            verify_usage: dict[str, Any] = {}
            if draft is not None and not problems:
                problems = await check_claims(self.session, checked, draft, self.toolbox)
                verify_usage = self.usage(self.session.calls[-1])
            await self.step(
                "verify",
                "Check the draft against its sources",
                started,
                passed=not problems,
                problems=problems,
                attempt=attempt,
                **verify_usage,
            )
            if draft is not None and not problems:
                return self.finish(
                    status=draft.status,
                    answer=draft.answer,
                    citations=resolve_citations(draft, self.toolbox),
                    confidence=draft.confidence,
                    verified=True,
                )
            await self.emit({"type": "draft_reset"})
            if attempt == MAX_ATTEMPTS:
                break
            attempt += 1
            messages.append(UserMessage(prompts.retry_block(problems)))

        if self.toolbox.pending_action is None:
            await self.toolbox.propose_ticket(
                f"The assistant couldn't verify an answer to: {decision.standalone_question}",
                "normal",
            )
        return self.finish(status="unverified", answer=prompts.UNVERIFIED, confidence="low")

    async def _think(self, messages: list[Message]) -> LlmCall:
        started = time.perf_counter()
        answer = AnswerStream()

        async def on_text(text: str) -> None:
            if new := answer.feed(text):
                await self.emit({"type": "draft", "text": new})

        async def on_restart() -> None:
            nonlocal answer
            answer = AnswerStream()
            await self.emit({"type": "draft_reset"})
            await self.step("fallback", "Switch to the backup provider", started)

        call = await self.session.complete(
            LlmRequest(
                purpose="agent",
                system=prompts.AGENT,
                # A copy: the caller goes on adding to the list.
                messages=list(messages),
                schema=json_schema(Draft),
                tools=TOOLS,
                effort="medium",
            ),
            on_text,
            on_restart,
        )
        if call.completion.tool_calls and answer.sent:
            await self.emit({"type": "draft_reset"})  # it was thinking aloud, not answering
        label = "Plan the next step" if call.completion.tool_calls else "Write the draft"
        await self.step("llm", label, started, **self.usage(call))
        return call

    async def _act(self, call: LlmCall) -> ToolResults:
        async def one(tool_call: Any) -> Any:
            started = time.perf_counter()
            run = await self.toolbox.run(tool_call)
            await self.step(
                "tool", tool_call.name, started, arguments=tool_call.arguments, **run.detail
            )
            if flagged := run.detail.get("flagged"):
                await self.step(
                    "guardrail",
                    "Removed instructions hidden in a document",
                    started,
                    documents=flagged,
                )
            return run.result

        # One after the other: search is quick, and source ids stay in a stable order.
        return ToolResults([await one(tool_call) for tool_call in call.completion.tool_calls])

    def _parse(self, text: str) -> tuple[Draft | None, list[str]]:
        try:
            draft = Draft.model_validate_json(text)
        except ValidationError:
            return None, ["The reply wasn't valid JSON in the required format."]
        if not draft.answer.strip():
            return None, ["The answer is empty."]
        return draft, check_citations(draft, self.toolbox)


async def run_agent(
    router: LlmRouter,
    request: AgentInput,
    before_call: Callable[[], Awaitable[None]] | None = None,
    on_done: Callable[[AgentAnswer | None, list[LlmCall], list[str]], Awaitable[None]]
    | None = None,
    on_step: Callable[[Event], None] | None = None,
) -> AsyncIterator[Event]:
    """Runs the agent and yields its events, ending with a `result`.

    The work happens in its own task. If the reader goes away (a closed browser tab), the task
    still finishes, so the answer is saved and the spend is recorded.
    """
    queue: asyncio.Queue[Event | BaseException | None] = asyncio.Queue()

    async def emit(event: Event) -> None:
        if on_step and event["type"] == "step":
            on_step(event)
        await queue.put(event)

    async def work() -> None:
        run = _Run(router, request, before_call, emit)
        answer: AgentAnswer | None = None
        try:
            answer = await run.answer()
        except Exception as error:
            await queue.put(error)
        finally:
            if on_done:
                try:
                    await on_done(answer, run.session.calls, run.toolbox.used)
                except Exception as error:
                    log.exception("could not record request %s", request.request_id)
                    await queue.put(error)
        if answer:
            await queue.put({"type": "result", "result": answer.model_dump(mode="json")})
        await queue.put(None)

    task = asyncio.create_task(work())
    _running.add(task)
    task.add_done_callback(_running.discard)
    while (item := await queue.get()) is not None:
        if isinstance(item, BaseException):
            raise item
        yield item


# asyncio only keeps weak references to tasks.
_running: set[asyncio.Task[None]] = set()


async def drain() -> None:
    """Waits for unfinished runs at shutdown."""
    if _running:
        await asyncio.wait(_running, timeout=30)
