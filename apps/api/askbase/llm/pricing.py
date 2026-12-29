"""USD per million tokens. Checked against both providers' price pages on 2026-12-29.

https://platform.claude.com/docs/en/about-claude/pricing
https://developers.openai.com/api/docs/pricing
"""

from dataclasses import dataclass

from askbase.llm.base import Usage


@dataclass(frozen=True)
class Price:
    input: float
    output: float
    cache_read: float
    cache_write: float


PRICES = {
    "claude-opus-5-6": Price(4.00, 20.00, 0.20, 5.00),
    "claude-sonnet-5-6": Price(2.00, 10.00, 0.10, 2.50),
    # For prompts up to 100K tokens. Askbase prompts stay far below that.
    "claude-haiku-5-5": Price(0.10, 0.50, 0.01, 0.125),
    "gpt-6.3-astra": Price(8.00, 40.00, 0.40, 10.00),
    "gpt-6.2-sol": Price(2.00, 10.00, 0.10, 2.50),
    "gpt-6.1-terra": Price(1.00, 5.00, 0.05, 1.25),
    "gpt-6-luna": Price(0.10, 0.50, 0.01, 0.125),
    "offline": Price(0, 0, 0, 0),
}


def price_for(model: str) -> Price:
    try:
        return PRICES[model]
    except KeyError:
        # Refusing is better than logging a cost of zero and letting the budget run on.
        raise RuntimeError(f"No price for {model}. Add it to askbase/llm/pricing.py.") from None


def cost_usd(model: str, usage: Usage) -> float:
    price = price_for(model)
    return (
        usage.input_tokens * price.input
        + usage.output_tokens * price.output
        + usage.cache_read_tokens * price.cache_read
        + usage.cache_write_tokens * price.cache_write
    ) / 1_000_000
