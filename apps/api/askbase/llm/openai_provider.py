import json
from typing import Any

import openai

from askbase.llm.base import (
    AssistantMessage,
    Completion,
    LlmRequest,
    Message,
    OnText,
    ProviderError,
    ToolCall,
    Usage,
    UserMessage,
)


def to_openai(messages: list[Message]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for message in messages:
        if isinstance(message, UserMessage):
            out.append({"role": "user", "content": message.text})
        elif isinstance(message, AssistantMessage):
            completion = message.completion
            if completion and completion.provider == "openai":
                out.extend(completion.native)
                continue
            if message.text:
                out.append({"role": "assistant", "content": message.text})
            for call in completion.tool_calls if completion else []:
                out.append(
                    {
                        "type": "function_call",
                        "call_id": call.id,
                        "name": call.name,
                        "arguments": json.dumps(call.arguments),
                    }
                )
        else:
            for result in message.results:
                out.append(
                    {
                        "type": "function_call_output",
                        "call_id": result.call.id,
                        "output": f"Error: {result.content}" if result.is_error else result.content,
                    }
                )
    return out


class OpenAIProvider:
    name = "openai"

    def __init__(self, api_key: str, **options: Any) -> None:
        self.client = openai.AsyncOpenAI(api_key=api_key, timeout=120, **options)

    async def close(self) -> None:
        await self.client.close()

    async def complete(self, model: str, request: LlmRequest, on_text: OnText) -> Completion:
        params: dict[str, Any] = {
            "model": model,
            "instructions": request.system,
            "input": to_openai(request.messages),
            "max_output_tokens": request.max_tokens,
            "reasoning": {"effort": request.effort},
            # Nothing is stored at OpenAI. Reasoning comes back encrypted and is sent along
            # again on the next step.
            "store": False,
            "include": ["reasoning.encrypted_content"],
            "text": {
                "format": {
                    "type": "json_schema",
                    "name": request.purpose,
                    "strict": True,
                    "schema": request.schema,
                }
            },
        }
        if request.tools:
            params["tools"] = [
                {
                    "type": "function",
                    "name": tool.name,
                    "description": tool.description,
                    "parameters": tool.schema,
                    "strict": True,
                }
                for tool in request.tools
            ]
        response = None
        try:
            stream = await self.client.responses.create(**params, stream=True)
            async with stream:
                async for event in stream:
                    if event.type == "response.output_text.delta":
                        await on_text(event.delta)
                    elif event.type in (
                        "response.completed",
                        "response.incomplete",
                        "response.failed",
                    ):
                        response = event.response
        except openai.APIStatusError as error:
            raise ProviderError(f"openai {error.status_code}: {error.code}") from error
        except openai.APIError as error:
            raise ProviderError(f"openai: {type(error).__name__}") from error

        if response is None or response.status != "completed":
            raise ProviderError(f"openai stopped early: {response.status if response else 'cut'}")
        if any(
            part.type == "refusal"
            for item in response.output
            if item.type == "message"
            for part in item.content
        ):
            raise ProviderError("openai refused the request")
        try:
            calls = [
                ToolCall(item.call_id, item.name, json.loads(item.arguments))
                for item in response.output
                if item.type == "function_call"
            ]
        except json.JSONDecodeError as error:
            raise ProviderError("openai: unreadable tool input") from error
        usage = response.usage
        # OpenAI counts cached tokens inside input_tokens; Askbase keeps them apart.
        read = usage.input_tokens_details.cached_tokens or 0
        written = usage.input_tokens_details.cache_write_tokens or 0
        return Completion(
            text=response.output_text,
            tool_calls=calls,
            usage=Usage(usage.input_tokens - read - written, usage.output_tokens, read, written),
            provider=self.name,
            model=model,
            native=[item.model_dump(exclude_none=True) for item in response.output],
        )
