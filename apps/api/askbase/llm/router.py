"""Chooses the model for each call, falls back to the other provider, and keeps the bill."""

import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from askbase.config import get_settings
from askbase.llm.anthropic_provider import AnthropicProvider
from askbase.llm.base import Completion, LlmRequest, OnText, Provider, ProviderError, Tier
from askbase.llm.offline import OfflineProvider
from askbase.llm.openai_provider import OpenAIProvider
from askbase.llm.pricing import cost_usd, price_for

log = logging.getLogger(__name__)

# The cheap model reads and labels. The strong one writes what the customer sees.
TIERS: dict[str, Tier] = {
    "route": "fast",
    "rerank": "fast",
    "verify": "fast",
    "agent": "strong",
}


@dataclass(frozen=True)
class Route:
    provider: Provider
    models: dict[Tier, str]


@dataclass(frozen=True)
class LlmCall:
    """One line on the bill."""

    purpose: str
    completion: Completion
    cost_usd: float
    latency_ms: int


async def _ignore(_: str) -> None:
    return None


class LlmRouter:
    """The configured providers, in the order they are tried."""

    def __init__(self, routes: list[Route]) -> None:
        if not routes:
            raise RuntimeError("No LLM provider is configured. Set ANTHROPIC_API_KEY.")
        for route in routes:
            for model in route.models.values():
                price_for(model)  # fail at start-up, not in the middle of an answer
        self.routes = routes

    @classmethod
    def from_settings(cls) -> "LlmRouter":
        s = get_settings()
        if s.llm_provider == "offline":
            return cls([Route(OfflineProvider(), {"strong": "offline", "fast": "offline"})])
        routes: dict[str, Route] = {}
        if s.anthropic_api_key:
            routes["anthropic"] = Route(
                AnthropicProvider(s.anthropic_api_key),
                {"strong": s.anthropic_strong_model, "fast": s.anthropic_fast_model},
            )
        if s.openai_api_key:
            routes["openai"] = Route(
                OpenAIProvider(s.openai_api_key),
                {"strong": s.openai_strong_model, "fast": s.openai_fast_model},
            )
        if s.llm_provider not in routes:
            raise RuntimeError(
                f"LLM_PROVIDER is {s.llm_provider} but its API key is empty. "
                "Set the key, or use LLM_PROVIDER=offline to look around without one."
            )
        return cls(sorted(routes.values(), key=lambda r: r.provider.name != s.llm_provider))

    @property
    def main_model(self) -> str:
        return self.routes[0].models["strong"]

    async def close(self) -> None:
        for route in self.routes:
            await route.provider.close()


class LlmSession:
    """All model calls of one request: the same route after a failure, and a running total."""

    def __init__(
        self,
        router: LlmRouter,
        before_call: Callable[[], Awaitable[None]] | None = None,
    ) -> None:
        self.routes = list(router.routes)
        self.before_call = before_call
        self.calls: list[LlmCall] = []

    @property
    def cost_usd(self) -> float:
        return sum(call.cost_usd for call in self.calls)

    async def complete(
        self,
        request: LlmRequest,
        on_text: OnText = _ignore,
        on_restart: Callable[[], Awaitable[None]] | None = None,
    ) -> LlmCall:
        """Runs one call. `on_restart` fires when streamed text has to be thrown away."""
        if self.before_call:
            await self.before_call()
        while True:
            route = self.routes[0]
            started = time.perf_counter()
            try:
                completion = await route.provider.complete(
                    route.models[TIERS[request.purpose]], request, on_text
                )
            except ProviderError as error:
                log.warning("%s call failed: %s", request.purpose, error)
                if len(self.routes) == 1:
                    raise
                # The rest of this request stays on the other provider. Going back and forth
                # would lose the prompt cache and the reasoning each time.
                self.routes.pop(0)
                if on_restart:
                    await on_restart()
                continue
            call = LlmCall(
                purpose=request.purpose,
                completion=completion,
                cost_usd=cost_usd(completion.model, completion.usage),
                latency_ms=round((time.perf_counter() - started) * 1000),
            )
            self.calls.append(call)
            return call
