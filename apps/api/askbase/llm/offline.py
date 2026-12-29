"""A stand-in that needs no API key.

It picks tools with a few patterns and answers by quoting the best passage. It exists so the
tests, the Playwright flow and a first look at the UI work without paying anyone. It is not a
language model, and no number in evals/report.md comes from it.
"""

import json
import re
from typing import Any

from askbase.llm.base import (
    Completion,
    LlmRequest,
    OnText,
    ToolCall,
    ToolResults,
    Usage,
    UserMessage,
)

WORD = re.compile(r"[a-z0-9']+")
STOP = set(
    "a an the is are was do does did can could i you we my your our it to of for in on at and or "
    "how what when where which who long much many if with from have has be will would".split()
)
OFF_TOPIC = re.compile(r"\b(poem|joke|president|capital of|python code|recipe|football)\b", re.I)
GREETING = re.compile(r"^\s*(hi|hello|hey|thanks|thank you)\b[\s!.]*$", re.I)
ORDER = re.compile(r"\bTH-\d{5}\b", re.I)
SHOPPING = re.compile(
    r"\b(in stock|cheapest|under \$|price of|how much is the|do you sell)\b", re.I
)


def _words(text: str) -> set[str]:
    return {word.rstrip("s") for word in WORD.findall(text.lower())} - STOP


def _overlap(query: str, passage: str) -> float:
    wanted = _words(query)
    return len(wanted & _words(passage)) / max(1, len(wanted))


class OfflineProvider:
    name = "offline"

    async def close(self) -> None:
        return None

    async def complete(self, model: str, request: LlmRequest, on_text: OnText) -> Completion:
        reply = getattr(self, f"_{request.purpose}")(request)
        if isinstance(reply, ToolCall):
            return Completion("", [reply], Usage(), self.name, model, native=[])
        text = json.dumps(reply)
        for start in range(0, len(text), 24):
            await on_text(text[start : start + 24])
        return Completion(text, [], Usage(), self.name, model, native=[])

    def _question(self, request: LlmRequest) -> str:
        first = next(m for m in reversed(request.messages) if isinstance(m, UserMessage))
        return first.text.rpartition("Question: ")[2]

    def _route(self, request: LlmRequest) -> dict[str, Any]:
        question = self._question(request)
        category = "company"
        if GREETING.search(question):
            category = "greeting"
        elif OFF_TOPIC.search(question):
            category = "off_topic"
        return {"category": category, "standalone_question": question}

    def _agent(self, request: LlmRequest) -> dict[str, Any] | ToolCall:
        question = self._question(request)
        results = [m for m in request.messages if isinstance(m, ToolResults)]
        if not results:
            return self._pick_tool(question)
        payload = json.loads(results[-1].results[-1].content)
        if payload.get("status") == "waiting_for_confirmation":
            return self._answer(
                "I've prepared a support ticket. Please check it and confirm to send it."
            )
        sources = payload.get("sources", [])
        best = max(sources, key=lambda s: _overlap(question, s["text"]), default=None)
        if best is None or _overlap(question, f"{best['title']} {best['text']}") < 0.3:
            return self._answer("I don't know. I couldn't find this in the documents.", "not_found")
        if best["id"].startswith(("P", "O")):
            quote = best["text"]
        else:
            sentences = [
                part
                for part in re.split(r"(?<=[.!?])\s+|\n+", best["text"])
                if len(part) > 20 and not part.startswith("|")
            ] or [best["text"]]
            quote = max(sentences, key=lambda s: _overlap(question, s))
        return self._answer(quote, citations=[{"source_id": best["id"], "quote": quote}])

    def _pick_tool(self, question: str) -> ToolCall:
        if order := ORDER.search(question):
            return ToolCall("call_1", "get_order", {"order_id": order[0].upper()})
        if re.search(r"\b(ticket|speak to a human|contact support)\b", question, re.I):
            return ToolCall(
                "call_1", "create_ticket", {"summary": question[:200], "priority": "normal"}
            )
        if SHOPPING.search(question):
            top = re.search(r"under \$?(\d+)", question)
            nouns = ("tent", "pack", "boot", "jacket", "stove", "filter", "headlamp", "rope")
            text = next((noun for noun in nouns if noun in question.lower()), None)
            filters: dict[str, Any] = {
                "text": text,
                "category": None,
                "brand": None,
                "min_price": None,
                "max_price": float(top[1]) if top else None,
                "in_stock_only": "in stock" in question.lower(),
                "specs": [],
                "sort": "price_asc",
                "limit": 5,
            }
            return ToolCall("call_1", "query_catalog", filters)
        return ToolCall("call_1", "search_docs", {"query": question})

    def _answer(
        self, answer: str, status: str = "answered", citations: list[dict[str, str]] | None = None
    ) -> dict[str, Any]:
        return {
            "answer": answer,
            "status": status,
            "citations": citations or [],
            "confidence": "medium" if status == "answered" else "low",
        }

    def _verify(self, request: LlmRequest) -> dict[str, Any]:
        return {"claims": []}

    def _rerank(self, request: LlmRequest) -> dict[str, Any]:
        payload = json.loads(self._question(request))
        return {"scores": [_overlap(payload["query"], p) * 10 for p in payload["passages"]]}
