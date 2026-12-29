from typing import Annotated, Any

from fastapi import APIRouter, Query

from askbase.auth import Owner, User
from askbase.db import fetch_all, fetch_one, tenant_tx

router = APIRouter(tags=["usage"])


@router.get("/usage")
async def usage(user: User, days: Annotated[int, Query(ge=1, le=90)] = 30) -> dict[str, Any]:
    async with tenant_tx(user) as conn:
        totals = await fetch_one(
            conn,
            """
            SELECT count(*) AS questions,
                   coalesce(sum(cost_usd), 0)::float AS cost_usd,
                   coalesce(avg(cost_usd) FILTER (WHERE NOT cached), 0)::float AS cost_per_answer,
                   coalesce(sum(input_tokens), 0) AS input_tokens,
                   coalesce(sum(output_tokens), 0) AS output_tokens,
                   percentile_cont(0.5) WITHIN GROUP (ORDER BY latency_ms)
                       FILTER (WHERE NOT cached) AS p50_ms,
                   percentile_cont(0.95) WITHIN GROUP (ORDER BY latency_ms)
                       FILTER (WHERE NOT cached) AS p95_ms,
                   count(*) FILTER (WHERE status IN ('not_found', 'unverified')) AS unknown,
                   count(*) FILTER (WHERE cached) AS cached
            FROM requests WHERE created_at >= current_date - (%s - 1)
            """,
            (days,),
        )
        daily = await fetch_all(
            conn,
            """
            SELECT d::date AS day, count(r.id) AS questions,
                   count(r.id) FILTER (WHERE r.status IN ('not_found', 'unverified')) AS unknown,
                   coalesce(sum(r.cost_usd), 0)::float AS cost_usd,
                   coalesce(sum(r.input_tokens + r.output_tokens), 0) AS tokens,
                   percentile_cont(0.95) WITHIN GROUP (ORDER BY r.latency_ms)
                       FILTER (WHERE NOT r.cached) AS p95_ms
            FROM generate_series(current_date - (%s - 1), current_date, interval '1 day') d
            LEFT JOIN requests r ON r.created_at >= d AND r.created_at < d + interval '1 day'
            GROUP BY d ORDER BY d
            """,
            (days,),
        )
        models = await fetch_all(
            conn,
            """
            SELECT model, purpose, count(*) AS calls,
                   sum(input_tokens + cache_read_tokens + cache_write_tokens) AS input_tokens,
                   sum(cache_read_tokens) AS cached_tokens, sum(output_tokens) AS output_tokens,
                   sum(cost_usd)::float AS cost_usd
            FROM llm_calls WHERE created_at >= current_date - (%s - 1)
            GROUP BY model, purpose ORDER BY cost_usd DESC, calls DESC
            """,
            (days,),
        )
        questions = await fetch_all(
            conn,
            """
            SELECT min(question) AS question, count(*) AS times,
                   bool_or(status IN ('not_found', 'unverified')) AS unknown
            FROM requests WHERE created_at >= current_date - (%s - 1)
            GROUP BY lower(rtrim(question, '?!. ')) ORDER BY times DESC, question LIMIT 10
            """,
            (days,),
        )
        budget = await fetch_one(
            conn,
            """
            SELECT monthly_token_budget AS total,
                   (SELECT coalesce(sum(input_tokens + output_tokens + cache_read_tokens
                                        + cache_write_tokens), 0)
                    FROM llm_calls WHERE created_at >= date_trunc('month', now())) AS used
            FROM tenants
            """,
        )
    return {
        "totals": totals,
        "daily": daily,
        "models": models,
        # Members see the numbers. What colleagues typed is for owners only.
        "top_questions": questions if user.role == "owner" else None,
        "budget": budget,
    }


@router.get("/tickets")
async def list_tickets(owner: Owner) -> list[dict]:
    async with tenant_tx(owner) as conn:
        return await fetch_all(
            conn,
            "SELECT t.number, t.summary, t.priority, t.status, t.created_at, u.name AS created_by "
            "FROM tickets t JOIN users u ON u.id = t.created_by ORDER BY t.number DESC LIMIT 50",
        )
