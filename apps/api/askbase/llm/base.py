"""Provider-neutral types. The agent only knows these; each provider translates them."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

Tier = Literal["strong", "fast"]
Purpose = Literal["route", "agent", "verify", "rerank", "judge"]
OnText = Callable[[str], Awaitable[None]]


class ProviderError(Exception):
    """The provider failed or refused. The router may try the other one."""


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    schema: dict[str, Any]


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any]


@dataclass(frozen=True)
class Usage:
    """Token counts. The four fields never overlap, so cost is a plain sum."""

    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0

    @property
    def total(self) -> int:
        return (
            self.input_tokens
            + self.output_tokens
            + self.cache_read_tokens
            + self.cache_write_tokens
        )


@dataclass
class Completion:
    text: str
    tool_calls: list[ToolCall]
    usage: Usage
    provider: str
    model: str
    # The provider's own content blocks (including encrypted reasoning). They are sent back
    # unchanged on the next step, and only to the provider that made them.
    native: Any = None


@dataclass(frozen=True)
class UserMessage:
    text: str


@dataclass(frozen=True)
class AssistantMessage:
    text: str
    completion: Completion | None = None


@dataclass(frozen=True)
class ToolResult:
    call: ToolCall
    content: str
    is_error: bool = False


@dataclass(frozen=True)
class ToolResults:
    results: list[ToolResult]


Message = UserMessage | AssistantMessage | ToolResults


@dataclass(frozen=True)
class LlmRequest:
    purpose: Purpose
    system: str
    messages: list[Message]
    schema: dict[str, Any]
    tools: list[ToolSpec] = field(default_factory=list)
    effort: Literal["low", "medium", "high"] = "medium"
    max_tokens: int = 16_000


class Provider(Protocol):
    name: str

    async def complete(self, model: str, request: LlmRequest, on_text: OnText) -> Completion: ...

    async def close(self) -> None: ...
