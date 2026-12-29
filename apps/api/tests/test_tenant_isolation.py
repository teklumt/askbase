"""Proof that one tenant can't reach another tenant's data.

These tests run as the same database role the app uses, and they deliberately leave out
WHERE clauses. If isolation depended on application code, they would fail.
"""

import psycopg
import pytest

from askbase.db import fetch_all, fetch_one, raw_tx, tenant_tx

INSERTS = {
    "documents": "INSERT INTO documents (tenant_id, title, source_type, source_key) "
    "VALUES (%(t)s, 'secret', 'markdown', 'secret.md')",
    "products": "INSERT INTO products (tenant_id, sku, name, category, brand, price, stock) "
    "VALUES (%(t)s, 'S-1', 'secret', 'c', 'b', 1, 1)",
    "orders": "INSERT INTO orders (tenant_id, order_id, customer_name, customer_email, status, "
    "shipping_method, placed_on, total) "
    "VALUES (%(t)s, 'O-1', 'n', 'e', 'shipped', 'standard', now(), 1)",
    "order_items": "INSERT INTO order_items (tenant_id, order_id, line, sku, name, quantity, "
    "unit_price) VALUES (%(t)s, 'O-1', 1, 'S-1', 'secret', 1, 1)",
    "chunks": "INSERT INTO chunks (tenant_id, document_id, ord, title, content, token_count, "
    "embedding) SELECT %(t)s, id, 0, 'secret', 'secret', 1, "
    "array_fill(0.1, ARRAY[384])::vector FROM documents LIMIT 1",
    "conversations": "INSERT INTO conversations (tenant_id, user_id, title) "
    "VALUES (%(t)s, %(u)s, 'secret')",
    "messages": "INSERT INTO messages (tenant_id, conversation_id, role, content) "
    "SELECT %(t)s, id, 'user', 'secret' FROM conversations LIMIT 1",
    "tickets": "INSERT INTO tickets (tenant_id, summary, priority, created_by) "
    "VALUES (%(t)s, 'secret', 'low', %(u)s)",
    "pending_actions": "INSERT INTO pending_actions (tenant_id, user_id, kind, payload) "
    "VALUES (%(t)s, %(u)s, 'create_ticket', '{}')",
    "requests": "INSERT INTO requests (id, tenant_id, question, status, model, latency_ms) "
    "VALUES (gen_random_uuid(), %(t)s, 'secret', 'answered', 'm', 1)",
    "llm_calls": "INSERT INTO llm_calls (tenant_id, request_id, purpose, provider, model, "
    "input_tokens, output_tokens, cache_read_tokens, cache_write_tokens, cost_usd, latency_ms) "
    "VALUES (%(t)s, gen_random_uuid(), 'p', 'p', 'm', 1, 1, 0, 0, 0, 1)",
    "response_cache": "INSERT INTO response_cache (tenant_id, key, result, expires_at) "
    "VALUES (%(t)s, 'k', '{}', now())",
    "api_keys": "INSERT INTO api_keys (tenant_id, name, prefix, key_hash, created_by) "
    "VALUES (%(t)s, 'n', 'p', gen_random_uuid()::text, %(u)s)",
}


async def test_app_role_cannot_bypass_rls():
    async with raw_tx() as conn:
        role = await fetch_one(
            conn, "SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user"
        )
        owned = await fetch_all(
            conn, "SELECT tablename FROM pg_tables WHERE tableowner = current_user"
        )
    assert role == {"rolsuper": False, "rolbypassrls": False}
    assert owned == []  # table owners skip their own policies


async def test_every_tenant_table_is_covered():
    """A new table with a tenant_id column must have RLS on and a case in INSERTS."""
    async with raw_tx() as conn:
        rows = await fetch_all(
            conn,
            "SELECT c.relname, c.relrowsecurity FROM pg_class c "
            "JOIN pg_attribute a ON a.attrelid = c.oid AND a.attname = 'tenant_id' "
            "JOIN pg_namespace n ON n.oid = c.relnamespace AND n.nspname = 'public' "
            "WHERE c.relkind = 'r'",
        )
    assert all(row["relrowsecurity"] for row in rows)
    assert {row["relname"] for row in rows} - {"memberships"} == set(INSERTS)


async def test_other_tenant_sees_and_changes_nothing(acme, globex):
    async with tenant_tx(acme.identity) as conn:
        for statement in INSERTS.values():
            params = {"t": acme.identity.tenant_id, "u": acme.identity.user_id}
            await conn.execute(statement, params)

    for table in INSERTS:
        async with tenant_tx(globex.identity) as conn:
            assert await fetch_all(conn, f"SELECT * FROM {table}") == [], table
            deleted = await conn.execute(f"DELETE FROM {table}")
            assert deleted.rowcount == 0, table

    for table in INSERTS:
        async with tenant_tx(acme.identity) as conn:
            assert len(await fetch_all(conn, f"SELECT * FROM {table}")) == 1, table


async def test_cannot_write_into_another_tenant(acme, globex):
    for table in ("documents", "products", "tickets", "requests"):
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            async with tenant_tx(globex.identity) as conn:
                params = {"t": acme.identity.tenant_id, "u": globex.identity.user_id}
                await conn.execute(INSERTS[table], params)


async def test_no_tenant_set_returns_nothing(acme):
    async with tenant_tx(acme.identity) as conn:
        await conn.execute(INSERTS["products"], {"t": acme.identity.tenant_id})
    async with raw_tx() as conn:
        for table in [*INSERTS, "tenants", "memberships"]:
            assert await fetch_all(conn, f"SELECT 1 FROM {table}") == [], table


async def test_password_hashes_are_unreadable(acme):
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        async with tenant_tx(acme.identity) as conn:
            await conn.execute("SELECT password_hash FROM users")
