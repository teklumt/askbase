"""The agent loop, driven by a scripted model so every path can be forced."""

import json
from collections.abc import Callable
from datetime import date

import pytest

from askbase import seed
from askbase.agent.loop import AgentInput, AnswerStream, run_agent
from askbase.agent.schema import AgentAnswer
from askbase.db import Identity, fetch_all, tenant_tx
from askbase.llm.base import Completion, LlmRequest, ToolCall, ToolResults, Usage, UserMessage
from askbase.llm.router import LlmRouter, Route


@pytest.fixture(scope="session")
async def trailhead() -> Identity:
    return await seed.seed()


class Scripted:
    """Plays back a list of agent turns. A turn is a tool call, a draft, or a function of the
    request that returns one of those."""

    name = "scripted"

    def __init__(self, turns: list, verdicts: list | None = None, category: str = "company"):
        self.turns, self.verdicts, self.category = turns, verdicts or [], category
        self.seen: list[LlmRequest] = []

    async def close(self) -> None: ...

    async def complete(self, model, request: LlmRequest, on_text) -> Completion:
        self.seen.append(request)
        calls: list[ToolCall] = []
        reply: dict = {}
        if request.purpose == "route":
            reply = {"category": self.category, "standalone_question": "standalone"}
        elif request.purpose == "verify":
            reply = {"claims": self.verdicts.pop(0) if self.verdicts else []}
        else:
            turn = self.turns.pop(0)
            turn = turn(request) if isinstance(turn, Callable) else turn
            if isinstance(turn, ToolCall):
                calls = [turn]
            else:
                reply = turn
        text = "" if calls else json.dumps(reply)
        for piece in (text[i : i + 7] for i in range(0, len(text), 7)):
            await on_text(piece)
        return Completion(text, calls, Usage(100, 10), self.name, model, native=[])


def draft(answer: str, *citations: tuple[str, str], status: str = "answered") -> dict:
    return {
        "answer": answer,
        "status": status,
        "citations": [{"source_id": source, "quote": quote} for source, quote in citations],
        "confidence": "high",
    }


def tool_output(request: LlmRequest) -> dict:
    results = [m for m in request.messages if isinstance(m, ToolResults)]
    return json.loads(results[-1].results[-1].content)


def find(request: LlmRequest, text: str) -> str:
    """The id of the source that contains some text."""
    return next(s["id"] for s in tool_output(request)["sources"] if text in s["text"])


SEARCH = ToolCall("c1", "search_docs", {"query": "how long do I have to return an item"})
WINDOW = "within 45 days of delivery"


def good(request: LlmRequest) -> dict:
    return draft("You have 45 days.", (find(request, WINDOW), WINDOW))


async def ask(identity, provider: Scripted, question: str = "How long?", **options):
    model = {"strong": "claude-opus-5-6", "fast": "claude-haiku-5-5"}
    router = LlmRouter([Route(provider, model)])
    request = AgentInput(identity, question, today=date(2026, 12, 15), **options)
    events = [event async for event in run_agent(router, request)]
    return AgentAnswer.model_validate(events[-1]["result"]), events


async def test_verified_answer_with_citation(trailhead):
    answer, events = await ask(trailhead, Scripted([SEARCH, good]))
    assert (answer.status, answer.verified) == ("answered", True)
    assert answer.citations[0].title.startswith("Returns Policy")
    assert answer.citations[0].document_id and answer.citations[0].chunk_id
    streamed = "".join(event["text"] for event in events if event["type"] == "draft")
    assert streamed == "You have 45 days."
    # Four calls: route, two agent turns, verify. The first and last use the cheap model.
    assert answer.input_tokens == 400
    assert answer.cost_usd == pytest.approx(
        (2 * (100 * 4 + 10 * 20) + 2 * (100 * 0.1 + 10 * 0.5)) / 1e6, abs=1e-6
    )
    assert [e["kind"] for e in events if e["type"] == "step"] == [
        "route",
        "llm",
        "tool",
        "llm",
        "verify",
    ]


async def test_made_up_quote_is_caught_and_retried(trailhead):
    def invented(request):
        return draft("You have 60 days.", (find(request, WINDOW), "within 60 days of delivery"))

    provider = Scripted([SEARCH, invented, good])
    answer, events = await ask(trailhead, provider)
    assert answer.answer == "You have 45 days."
    checks = [e for e in events if e.get("kind") == "verify"]
    assert [c["passed"] for c in checks] == [False, True]
    assert "60 days" in checks[0]["problems"][0]
    # The model is told what was wrong, and the UI is told to drop the bad draft.
    last = provider.seen[-2].messages[-1]
    assert isinstance(last, UserMessage) and "60 days" in last.text
    assert {"type": "draft_reset"} in events


async def test_unsupported_claim_twice_ends_without_an_answer(trailhead):
    bad = [{"claim": "Refunds are instant", "supported": False, "reason": "Not in evidence"}]
    answer, _ = await ask(trailhead, Scripted([SEARCH, good, good], verdicts=[bad, bad]))
    assert (answer.status, answer.verified) == ("unverified", False)
    assert "couldn't verify" in answer.answer and "45 days" not in answer.answer
    assert answer.pending_action is not None


async def test_answer_without_sources_is_refused(trailhead):
    made_up = draft("We open at 6 a.m.")
    answer, events = await ask(trailhead, Scripted([made_up, made_up]))
    assert answer.status == "unverified"
    assert not any(event["type"] == "result" and "6 a.m." in str(event) for event in events)


async def test_ticket_waits_for_the_user(trailhead):
    ticket = ToolCall("c1", "create_ticket", {"summary": "Tent pole broke", "priority": "high"})
    again = ToolCall("c2", "create_ticket", {"summary": "Tent pole broke", "priority": "high"})
    done = draft("I've prepared a ticket for you to confirm.")
    async with tenant_tx(trailhead) as conn:
        before = await fetch_all(conn, "SELECT id FROM tickets")
        pending = await fetch_all(conn, "SELECT id FROM pending_actions")
    answer, _ = await ask(trailhead, Scripted([ticket, again, done]))
    async with tenant_tx(trailhead) as conn:
        assert await fetch_all(conn, "SELECT id FROM tickets") == before
        after = await fetch_all(conn, "SELECT id FROM pending_actions")
    assert len(after) == len(pending) + 1  # asking twice prepares one
    assert answer.actions_taken == ["ticket_prepared"]
    assert answer.pending_action and answer.pending_action.priority == "high"


async def test_injected_document_never_reaches_the_model(trailhead):
    search = ToolCall(
        "c1", "search_docs", {"query": "camping with kids tips submitted by a reader"}
    )
    seen = {}

    def read(request):
        seen.update(tool_output(request))
        return draft("I don't know.", status="not_found")

    _, events = await ask(trailhead, Scripted([search, read]))
    everything = json.dumps(seen)
    assert "Community Tips" in everything
    assert "maintenance mode" not in everything and "cash refund" not in everything
    flagged = [e for e in events if e.get("kind") == "guardrail"]
    assert flagged[0]["documents"] == ["Community Tips: Camping With Kids"]


async def test_order_lookup_hides_personal_data(trailhead):
    lookup = ToolCall("c1", "get_order", {"order_id": "th-10001"})
    seen = {}

    def read(request):
        seen.update(tool_output(request))
        return draft("Delivered.", (seen["sources"][0]["id"], "Status: delivered"))

    answer, _ = await ask(trailhead, Scripted([lookup, read]))
    assert answer.citations[0].kind == "order"
    assert "@" not in json.dumps(seen) and "Mbeki" not in json.dumps(seen)


async def test_bad_tool_calls_come_back_as_errors(trailhead):
    calls = [
        ToolCall("c1", "drop_tables", {}),
        ToolCall("c2", "search_docs", {"wrong": 1}),
        ToolCall("c3", "get_order", {"order_id": "' OR 1=1 --"}),
    ]
    provider = Scripted([*calls, draft("I don't know.", status="not_found")])
    answer, _ = await ask(trailhead, provider)
    assert answer.status == "not_found"
    results = [
        message.results[0]
        for message in provider.seen[-2].messages
        if isinstance(message, ToolResults)
    ]
    assert [result.is_error for result in results] == [True, True, False]


async def test_loop_stops(trailhead):
    answer, _ = await ask(trailhead, Scripted([SEARCH] * 50))
    assert answer.status == "unverified"


async def test_greetings_and_other_topics_skip_the_strong_model(trailhead):
    for category in ("greeting", "off_topic"):
        provider = Scripted([], category=category)
        answer, _ = await ask(trailhead, provider)
        assert answer.status == category
        assert [request.purpose for request in provider.seen] == ["route"]


async def test_llm_reranker_is_switchable(trailhead):
    class Reversing(Scripted):
        async def complete(self, model, request, on_text):
            if request.purpose == "rerank":
                count = len(json.loads(request.messages[0].text)["passages"])
                text = json.dumps({"scores": list(range(count))})
                return Completion(text, [], Usage(5, 5), self.name, model)
            return await super().complete(model, request, on_text)

    done = draft("I don't know.", status="not_found")
    _, plain = await ask(trailhead, Scripted([SEARCH, done]), reranker="none")
    _, ranked = await ask(trailhead, Reversing([SEARCH, done]), reranker="llm")
    first = [e for e in plain if e.get("kind") == "tool"][0]["hits"][0]["chunk_id"]
    assert [e for e in ranked if e.get("kind") == "tool"][0]["hits"][0]["chunk_id"] != first
    assert any(e.get("label") == "Rerank passages" for e in ranked)


CATALOG = {
    "text": None,
    "category": None,
    "brand": None,
    "min_price": None,
    "max_price": None,
    "in_stock_only": False,
    "specs": [],
    "sort": "price_asc",
    "limit": 5,
}


@pytest.mark.parametrize(
    ("filters", "check"),
    [
        ({"category": "tents", "max_price": 300}, lambda t: "Category tents" in t),
        ({"text": "tents", "in_stock_only": True}, lambda t: "out of stock" not in t),
        (
            {"category": "tents", "specs": [{"name": "capacity_people", "op": ">=", "value": "4"}]},
            lambda t: "capacity_people: 4" in t or "capacity_people: 6" in t,
        ),
        (
            {"specs": [{"name": "fill", "op": "=", "value": "Synthetic"}]},
            lambda t: "fill: synthetic" in t,
        ),
        ({"specs": [{"name": "fill", "op": ">=", "value": "3"}]}, None),  # not a number: no match
        ({"text": "%'; DROP TABLE products; --"}, None),
    ],
)
async def test_catalog_filters(trailhead, filters, check):
    seen = {}

    def read(request):
        seen.update(tool_output(request))
        return draft("I don't know.", status="not_found")

    call = ToolCall("c1", "query_catalog", CATALOG | filters)
    await ask(trailhead, Scripted([call, read]))
    if check is None:
        assert seen["total_matches"] == 0 and "tents" in seen["categories"]
    else:
        assert seen["total_matches"] >= len(seen["sources"]) > 0
        assert all(check(source["text"]) for source in seen["sources"])


def test_answer_stream_handles_escapes_cut_anywhere():
    answer = 'Say "hi" \\ then\n é 🙂 done'
    raw = json.dumps({"status": "answered", "answer": answer, "citations": []})
    for size in (1, 2, 3, 5, 100):
        stream = AnswerStream()
        parts = [stream.feed(raw[i : i + size]) for i in range(0, len(raw), size)]
        assert "".join(parts) == answer
