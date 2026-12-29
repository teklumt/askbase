"""Loads the synthetic Trailhead Supply tenant. Run it again to refresh the data."""

import asyncio
import csv
from pathlib import Path

from psycopg import errors

from askbase import db
from askbase.auth import hash_password
from askbase.catalog import parse_catalog, replace_catalog
from askbase.config import get_settings
from askbase.db import Identity, fetch_one, raw_tx, tenant_tx
from askbase.ingestion.service import process, register

OWNER = "owner@trailhead.example"


async def trailhead() -> Identity:
    """The demo tenant, created on first use."""
    settings = get_settings()
    async with raw_tx() as conn:
        row = await fetch_one(conn, "SELECT * FROM auth_find_login(%s)", (OWNER,))
        if row is None:
            await conn.execute(
                "SELECT auth_create_org(%s, 'Teklu', %s, 'Trailhead Supply', 'trailhead', %s)",
                (
                    OWNER,
                    await hash_password(settings.demo_owner_password),
                    settings.default_monthly_token_budget,
                ),
            )
            row = await fetch_one(conn, "SELECT * FROM auth_find_login(%s)", (OWNER,))
    assert row
    return Identity(row["tenant_id"], row["user_id"], "owner", row["tenant_name"])


async def add_demo_member(owner: Identity) -> None:
    settings = get_settings()
    try:
        async with tenant_tx(owner) as conn:
            await conn.execute(
                "SELECT auth_add_member(%s, 'Demo visitor', %s, 'member')",
                (settings.demo_member_email, await hash_password(settings.demo_member_password)),
            )
    except errors.UniqueViolation:
        pass


async def load_orders(owner: Identity, folder: Path) -> int:
    with (folder / "orders.csv").open() as heads, (folder / "order_items.csv").open() as lines:
        orders = [{k: v or None for k, v in row.items()} for row in csv.DictReader(heads)]
        items = list(csv.DictReader(lines))
    async with tenant_tx(owner) as conn:
        await conn.execute("DELETE FROM orders")
        async with conn.cursor() as cursor:
            await cursor.executemany(
                "INSERT INTO orders (tenant_id, order_id, customer_name, customer_email, status, "
                "shipping_method, tracking_number, placed_on, shipped_on, delivered_on, total) "
                "VALUES (%(tenant)s, %(order_id)s, %(customer_name)s, %(customer_email)s, "
                "%(status)s, %(shipping_method)s, %(tracking_number)s, %(placed_on)s, "
                "%(shipped_on)s, %(delivered_on)s, %(total)s)",
                [{**order, "tenant": owner.tenant_id} for order in orders],
            )
            await cursor.executemany(
                "INSERT INTO order_items (tenant_id, order_id, line, sku, name, quantity, "
                "unit_price) VALUES (%(tenant)s, %(order_id)s, %(line)s, %(sku)s, %(name)s, "
                "%(quantity)s, %(unit_price)s)",
                [{**item, "tenant": owner.tenant_id} for item in items],
            )
    return len(orders)


async def seed() -> Identity:
    folder = get_settings().seed_dir
    owner = await trailhead()
    await add_demo_member(owner)

    results: dict[str, int] = {}
    for path in sorted((folder / "docs").iterdir()):
        source_type = "pdf" if path.suffix == ".pdf" else "markdown"
        async with tenant_tx(owner) as conn:
            document_id = await register(
                conn, owner, source_type, path.name, path.stem, path.read_bytes()
            )
        outcome = await process(owner, document_id)
        results[outcome] = results.get(outcome, 0) + 1
    print("documents:", ", ".join(f"{count} {name}" for name, count in results.items()))
    if results.get("failed"):
        raise SystemExit("some documents could not be read, see the log above")

    products = parse_catalog((folder / "catalog.csv").read_bytes())
    async with tenant_tx(owner) as conn:
        await replace_catalog(conn, owner, products)
    print(f"products: {len(products)}")
    print(f"orders: {await load_orders(owner, folder)}")
    return owner


async def main() -> None:
    await db.open_pool()
    try:
        await seed()
    finally:
        await db.close_pool()


if __name__ == "__main__":
    asyncio.run(main())
