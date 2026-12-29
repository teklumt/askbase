from typing import Any, cast

import anthropic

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


def to_anthropic(messages: list[Message]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for message in messages:
        if isinstance(message, UserMessage):
            out.append({"role": "user", "content": message.text})
        elif isinstance(message, AssistantMessage):
            completion = message.completion
            if completion and completion.provider == "anthropic":
                out.append({"role": "assistant", "content": completion.native})
                continue
            content: list[dict[str, Any]] = []
            if message.text:
                content.append({"type": "text", "text": message.text})
            for call in completion.tool_calls if completion else []:
                content.append(
                    {"type": "tool_use", "id": call.id, "name": call.name, "input": call.arguments}
                )
            out.append({"role": "assistant", "content": content})
        else:
            out.append(
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "tool_result",
                            "tool_use_id": result.call.id,
                            "content": result.content,
                            "is_error": result.is_error,
                        }
                        for result in message.results
                    ],
                }
            )
    return out


class AnthropicProvider:
    name = "anthropic"

    def __init__(self, api_key: str, **options: Any) -> None:
        self.client = anthropic.AsyncAnthropic(api_key=api_key, timeout=120, **options)

    async def close(self) -> None:
        await self.client.close()

    async def complete(self, model: str, request: LlmRequest, on_text: OnText) -> Completion:
        params: dict[str, Any] = {
            "model": model,
            "max_tokens": request.max_tokens,
            # Tools and system never change between requests, so they are cached together.
            "system": [
                {
                    "type": "text",
                    "text": request.system,
                    "cache_control": {"type": "ephemeral"},
                }
            ],
            "messages": to_anthropic(request.messages),
            "output_config": {
                "effort": request.effort,
                "format": {"type": "json_schema", "schema": request.schema},
            },
        }
        if request.tools:
            params["tools"] = [
                {
                    "name": tool.name,
                    "description": tool.description,
                    "input_schema": tool.schema,
                    "strict": True,
                }
                for tool in request.tools
            ]
            # In the tool loop each step repeats the one before it, so that part is cached too.
            params["cache_control"] = {"type": "ephemeral"}
        try:
            async with self.client.messages.stream(**params) as stream:
                async for text in stream.text_stream:
                    await on_text(text)
                message = await stream.get_final_message()
        except anthropic.APIStatusError as error:
            raise ProviderError(f"anthropic {error.status_code}: {error.type}") from error
        except anthropic.APIError as error:
            raise ProviderError(f"anthropic: {type(error).__name__}") from error
        except ValueError as error:  # the SDK's error for tool input it can't parse
            raise ProviderError("anthropic: unreadable tool input") from error

        # Any other stop (refusal, max_tokens, schema_enforcement_failed) can leave half an
        # answer or a tool call that must not run.
        if message.stop_reason not in ("end_turn", "tool_use"):
            raise ProviderError(f"anthropic stopped early: {message.stop_reason}")
        usage = message.usage
        return Completion(
            text="".join(block.text for block in message.content if block.type == "text"),
            tool_calls=[
                ToolCall(block.id, block.name, cast(dict[str, Any], block.input))
                for block in message.content
                if block.type == "tool_use"
            ],
            usage=Usage(
                usage.input_tokens,
                usage.output_tokens,
                usage.cache_read_input_tokens or 0,
                usage.cache_creation_input_tokens or 0,
            ),
            provider=self.name,
            model=model,
            native=message.content,
        )
