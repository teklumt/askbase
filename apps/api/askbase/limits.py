"""Rate limits and spending limits.

The budget is read again before every model call, so a request that runs into it stops there.
The most a tenant can go over is the size of the calls already in flight.
"""

from askbase.cache import hit_limit
from askbase.config import get_settings
from askbase.db import Identity, fetch_one, tenant_tx


class LimitReached(Exception):
    """The message is shown to the user as it is."""


async def check_rate(identity: Identity) -> None:
    limit = get_settings().rate_limit_per_minute
    if await hit_limit(f"rate:{identity.tenant_id}", limit):
        raise LimitReached("Too many questions at once. Please wait a minute and try again.")


async def check_budget(identity: Identity) -> None:
    async with tenant_tx(identity) as conn:
        row = await fetch_one(
            conn,
            """
            SELECT monthly_token_budget AS budget, global_month_spend_usd()::float AS global_usd,
                   (SELECT coalesce(sum(input_tokens + output_tokens + cache_read_tokens
                                        + cache_write_tokens), 0)
                    FROM llm_calls WHERE created_at >= date_trunc('month', now())) AS used
            FROM tenants
            """,
        )
    if row is None or row["used"] >= row["budget"]:
        raise LimitReached("This organization has used its token budget for the month.")
    if row["global_usd"] >= get_settings().global_monthly_usd_cap:
        raise LimitReached("The demo has reached its spending limit for this month.")
