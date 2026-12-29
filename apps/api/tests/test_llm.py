"""Both providers run through their real SDKs against a fake HTTP server."""

import json

import anthropic
import httpx2
import openai
import pytest

from askbase.llm.anthropic_provider import AnthropicProvider
from askbase.llm.base import (
    AssistantMessage,
    Completion,
    LlmRequest,
    ProviderError,
    ToolCall,
    ToolResult,
    ToolResults,
    ToolSpec,
    Usage,
    UserMessage,
)
from askbase.llm.openai_provider import OpenAIProvider
from askbase.llm.pricing import cost_usd
from askbase.llm.router import LlmRouter, LlmSession, Route

SCHEMA = {
    "type": "object",
    "properties": {"answer": {"type": "string"}},
    "required": ["answer"],
    "additionalProperties": False,
}
TOOL = ToolSpec("search_docs", "Search.", SCHEMA)
CALL = ToolCall("call_9", "search_docs", {"query": "returns"})


def request(messages=None) -> LlmRequest:
    return LlmRequest(
        purpose="agent",
        system="Be brief.",
        messages=messages or [UserMessage("Hi")],
        schema=SCHEMA,
        tools=[TOOL],
    )


def sse(events: list[dict]) -> httpx2.Response:
    body = "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events)
    return httpx2.Response(200, headers={"content-type": "text/event-stream"}, text=body)


def claude_events(blocks: list[dict], stop: str) -> list[dict]:
    usage = {
        "input_tokens": 10,
        "output_tokens": 1,
        "cache_read_input_tokens": 100,
        "cache_creation_input_tokens": 20,
    }
    message = {
        "id": "msg_1",
        "type": "message",
        "role": "assistant",
        "model": "claude-opus-5-6",
        "content": [],
        "stop_reason": None,
        "stop_sequence": None,
        "usage": usage,
    }
    events: list[dict] = [{"type": "message_start", "message": message}]
    for index, block in enumerate(blocks):
        if block["type"] == "text":
            start = {"type": "text", "text": ""}
            delta = {"type": "text_delta", "text": block["text"]}
        else:
            start = {**block, "input": {}}
            delta = {"type": "input_json_delta", "partial_json": json.dumps(block["input"])}
        events += [
            {"type": "content_block_start", "index": index, "content_block": start},
            {"type": "content_block_delta", "index": index, "delta": delta},
            {"type": "content_block_stop", "index": index},
        ]
    events += [
        {
            "type": "message_delta",
            "delta": {"stop_reason": stop, "stop_sequence": None},
            "usage": {"output_tokens": 30},
        },
        {"type": "message_stop"},
    ]
    return events


def openai_events(output: list[dict], status: str = "completed") -> list[dict]:
    response = {
        "id": "resp_1",
        "object": "response",
        "created_at": 1,
        "model": "gpt-6.2-sol",
        "status": status,
        "output": output,
        "parallel_tool_calls": True,
        "tool_choice": "auto",
        "tools": [],
        "usage": {
            "input_tokens": 130,
            "input_tokens_details": {"cached_tokens": 100, "cache_write_tokens": 20},
            "output_tokens": 30,
            "output_tokens_details": {"reasoning_tokens": 0},
            "total_tokens": 160,
        },
    }
    return [
        {
            "type": "response.output_text.delta",
            "delta": '{"answer": "ok"}',
            "item_id": "m",
            "output_index": 0,
            "content_index": 0,
            "sequence_number": 1,
            "logprobs": [],
        },
        {"type": f"response.{status}", "response": response, "sequence_number": 2},
    ]


OPENAI_TEXT = {
    "type": "message",
    "id": "m",
    "role": "assistant",
    "status": "completed",
    "content": [{"type": "output_text", "text": '{"answer": "ok"}', "annotations": []}],
}


def claude(reply, seen: list | None = None) -> AnthropicProvider:
    def answer(http: httpx2.Request) -> httpx2.Response:
        if seen is not None:
            seen.append(json.loads(http.content))
        return reply

    transport = anthropic.DefaultAsyncHttpxClient(transport=httpx2.MockTransport(answer))
    return AnthropicProvider("test", http_client=transport, max_retries=0)


def gpt(reply, seen: list | None = None) -> OpenAIProvider:
    def answer(http) -> httpx2.Response:
        if seen is not None:
            seen.append(json.loads(http.content))
        return reply

    transport = openai.DefaultAsyncHttpxClient(transport=httpx2.MockTransport(answer))
    return OpenAIProvider("test", http_client=transport, max_retries=0)


async def collect(provider, model: str, req: LlmRequest) -> tuple[Completion, str]:
    streamed: list[str] = []

    async def on_text(text: str) -> None:
        streamed.append(text)

    return await provider.complete(model, req, on_text), "".join(streamed)


async def test_anthropic_text_tools_and_usage():
    seen: list = []
    blocks = [
        {"type": "text", "text": "Looking."},
        {"type": "tool_use", "id": "t1", "name": "search_docs", "input": {"query": "x"}},
    ]
    provider = claude(sse(claude_events(blocks, "tool_use")), seen)
    completion, streamed = await collect(provider, "claude-opus-5-6", request())
    assert streamed == "Looking."
    assert completion.tool_calls == [ToolCall("t1", "search_docs", {"query": "x"})]
    assert completion.usage == Usage(10, 30, 100, 20)
    assert seen[0]["output_config"]["format"]["type"] == "json_schema"
    assert seen[0]["tools"][0]["strict"] is True
    assert seen[0]["system"][0]["cache_control"] == {"type": "ephemeral"}


async def test_openai_text_and_usage():
    seen: list = []
    provider = gpt(sse(openai_events([OPENAI_TEXT])), seen)
    completion, streamed = await collect(provider, "gpt-6.2-sol", request())
    assert completion.text == streamed == '{"answer": "ok"}'
    # The same traffic gives the same four numbers with either provider.
    assert completion.usage == Usage(10, 30, 100, 20)
    assert seen[0]["store"] is False


async def test_native_blocks_go_back_unchanged_and_only_to_their_own_provider():
    blocks = [{"type": "tool_use", "id": "t1", "name": "search_docs", "input": {"query": "x"}}]
    first, _ = await collect(
        claude(sse(claude_events(blocks, "tool_use"))), "claude-opus-5-6", request()
    )
    history = [
        UserMessage("Hi"),
        AssistantMessage(first.text, first),
        ToolResults([ToolResult(first.tool_calls[0], "found")]),
    ]
    done = [{"type": "text", "text": '{"answer": "ok"}'}]
    to_claude: list = []
    await collect(
        claude(sse(claude_events(done, "end_turn")), to_claude), "claude-opus-5-6", request(history)
    )
    assert to_claude[0]["messages"][1]["content"][0]["type"] == "tool_use"
    assert to_claude[0]["messages"][2]["content"][0]["tool_use_id"] == "t1"

    to_openai: list = []
    await collect(
        gpt(sse(openai_events([OPENAI_TEXT])), to_openai), "gpt-6.2-sol", request(history)
    )
    kinds = [item.get("type") for item in to_openai[0]["input"][1:]]
    assert kinds == ["function_call", "function_call_output"]


@pytest.mark.parametrize("stop", ["max_tokens", "refusal", "schema_enforcement_failed"])
async def test_anthropic_early_stop_is_an_error(stop):
    blocks = [{"type": "tool_use", "id": "t1", "name": "search_docs", "input": {"query": "x"}}]
    with pytest.raises(ProviderError, match=stop):
        await collect(claude(sse(claude_events(blocks, stop))), "claude-opus-5-6", request())


async def test_openai_incomplete_is_an_error():
    with pytest.raises(ProviderError, match="incomplete"):
        await collect(gpt(sse(openai_events([], "incomplete"))), "gpt-6.2-sol", request())


async def test_fallback_moves_the_request_to_the_other_provider():
    broken = httpx2.Response(
        529, json={"type": "error", "error": {"type": "overloaded_error", "message": "busy"}}
    )
    router = LlmRouter(
        [
            Route(claude(broken), {"strong": "claude-opus-5-6", "fast": "claude-haiku-5-5"}),
            Route(
                gpt(sse(openai_events([OPENAI_TEXT]))),
                {"strong": "gpt-6.2-sol", "fast": "gpt-6-luna"},
            ),
        ]
    )
    session = LlmSession(router)
    restarts = []

    async def on_restart() -> None:
        restarts.append(1)

    call = await session.complete(request(), on_restart=on_restart)
    assert call.completion.model == "gpt-6.2-sol"
    assert restarts == [1]
    assert [route.provider.name for route in session.routes] == ["openai"]
    # A failure in one request doesn't change where the next one starts.
    assert LlmSession(router).routes[0].provider.name == "anthropic"


async def test_last_provider_failing_raises():
    broken = httpx2.Response(500, json={"error": {"message": "no", "code": "server_error"}})
    router = LlmRouter([Route(gpt(broken), {"strong": "gpt-6.2-sol", "fast": "gpt-6-luna"})])
    with pytest.raises(ProviderError):
        await LlmSession(router).complete(request())


def test_cost_adds_up():
    usage = Usage(1_000_000, 100_000, 1_000_000, 0)
    assert cost_usd("claude-opus-5-6", usage) == pytest.approx(4 + 2 + 0.2)


def test_unknown_model_is_refused_at_startup():
    with pytest.raises(RuntimeError, match="No price"):
        LlmRouter([Route(gpt(None), {"strong": "gpt-99", "fast": "gpt-6-luna"})])
