"""Catalog import and the read-only product and order lookups."""

import csv
import io
import json
from decimal import Decimal, InvalidOperation

from askbase.db import Conn, Identity
from askbase.ingestion.service import bump_kb_version

REQUIRED = {"sku", "name", "category", "price", "stock"}
MAX_ROWS = 20_000


class CatalogError(Exception):
    pass


def parse_catalog(raw: bytes) -> list[tuple]:
    try:
        reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
        fields = set(reader.fieldnames or [])
        rows = list(reader)
    except (UnicodeDecodeError, csv.Error) as error:
        raise CatalogError("This isn't a readable CSV file.") from error
    if missing := REQUIRED - fields:
        raise CatalogError(f"Missing columns: {', '.join(sorted(missing))}.")
    if not rows:
        raise CatalogError("The file has no products in it.")
    if len(rows) > MAX_ROWS:
        raise CatalogError(f"A catalog can have up to {MAX_ROWS} products.")

    products: dict[str, tuple] = {}
    for line, row in enumerate(rows, start=2):
        try:
            sku, name = (row["sku"] or "").strip(), (row["name"] or "").strip()
            price, stock = Decimal(row["price"]), int(row["stock"])
            specs = json.loads(row.get("specs") or "{}")
            valid = sku and name and price.is_finite() and price >= 0 and stock >= 0
            if not valid or not isinstance(specs, dict):
                raise ValueError
        except (ValueError, TypeError, InvalidOperation) as error:
            raise CatalogError(f"Line {line} has a missing or invalid value.") from error
        products[sku] = (
            sku,
            name,
            (row["category"] or "").strip().lower(),
            (row.get("brand") or "").strip(),
            (row.get("description") or "").strip(),
            json.dumps(specs),
            price,
            stock,
        )
    return list(products.values())


async def replace_catalog(conn: Conn, identity: Identity, products: list[tuple]) -> None:
    await conn.execute("DELETE FROM products")
    async with conn.cursor() as cursor:
        await cursor.executemany(
            "INSERT INTO products (tenant_id, sku, name, category, brand, description, specs, "
            "price, stock) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
            [(identity.tenant_id, *product) for product in products],
        )
    await bump_kb_version(conn)
