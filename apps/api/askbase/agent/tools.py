"""The agent's tools. Inputs are typed, reads are parameterized, and the only write waits for
the user."""

import json
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from psycopg.types.json import Jsonb
from pydantic import Field, ValidationError

from askbase.agent.schema import PendingAction, Strict, json_schema
from askbase.db import Conn, Identity, fetch_all, fetch_one, tenant_tx
from askbase.guardrails import remove_injections
from askbase.llm.base import ToolCall, ToolResult, ToolSpec
from askbase.retrieval.search import Hit, LlmRerank, Reranker, search


class SearchDocs(Strict):
    query: str = Field(description="What to look for, in plain words.")


class SpecFilter(Strict):
    name: str = Field(description="Exact spec name, such as capacity_people or waterproof_mm.")
    op: Literal["=", ">=", "<="]
    value: str = Field(description="The value to compare with, such as 3, true or synthetic.")


class QueryCatalog(Strict):
    text: str | None = Field(description="Words that must all be in the product name or SKU.")
    category: str | None = Field(description="Exact category name, or null if you don't know it.")
    brand: str | None
    min_price: float | None
    max_price: float | None
    in_stock_only: bool
    specs: list[SpecFilter]
    sort: Literal["price_asc", "price_desc", "name"]
    limit: int = Field(description="How many products to return, from 1 to 20.")


class GetOrder(Strict):
    order_id: str = Field(description="The order number, such as TH-10042.")


class CreateTicket(Strict):
    summary: str = Field(description="One or two sentences on what the user needs.")
    priority: Literal["low", "normal", "high"]


DESCRIPTIONS: dict[str, tuple[type[Strict], str]] = {
    "search_docs": (
        SearchDocs,
        "Searches the company's documents: policies, FAQs, guides, store information. Returns "
        "the best passages.",
    ),
    "query_catalog": (
        QueryCatalog,
        "Looks up products with filters. Returns matching products with price, stock and specs, "
        "and how many match in total. When nothing matches, it returns the category names and "
        "spec names that exist, so you can try again.",
    ),
    "get_order": (GetOrder, "Looks up one order by its number: status, dates, items and total."),
    "create_ticket": (
        CreateTicket,
        "Prepares a support ticket for the user to confirm. Nothing is sent until they do.",
    ),
}

TOOLS = [
    ToolSpec(name, description, json_schema(model))
    for name, (model, description) in DESCRIPTIONS.items()
]


class ToolInputError(Exception):
    """A message for the model, so it can correct its call."""


@dataclass
class Source:
    """One piece of evidence. Citations point at these."""

    id: str
    kind: Literal["document", "product", "order"]
    title: str
    text: str
    document_id: UUID | None = None
    chunk_id: UUID | None = None


@dataclass
class ToolRun:
    """What the trace panel shows for a tool call."""

    result: ToolResult
    detail: dict[str, Any]


@dataclass
class Toolbox:
    identity: Identity
    reranker: Reranker | None = None
    llm_rerank: LlmRerank | None = None
    sources: dict[str, Source] = field(default_factory=dict)
    pending_action: PendingAction | None = None
    used: list[str] = field(default_factory=list)

    async def run(self, call: ToolCall) -> ToolRun:
        self.used.append(call.name)
        entry = DESCRIPTIONS.get(call.name)
        try:
            if entry is None:
                raise ToolInputError(f"There is no tool called {call.name}.")
            arguments = entry[0].model_validate(call.arguments)
            handler: Callable[[Any], Awaitable[tuple[dict[str, Any], dict[str, Any]]]] = getattr(
                self, f"_{call.name}"
            )
            payload, detail = await handler(arguments)
        except ValidationError as error:
            fields = ", ".join(str(e["loc"][0]) for e in error.errors() if e["loc"])
            return ToolRun(
                ToolResult(call, f"Invalid input: {fields}", is_error=True), {"error": fields}
            )
        except ToolInputError as error:
            return ToolRun(ToolResult(call, str(error), is_error=True), {"error": str(error)})
        return ToolRun(ToolResult(call, json.dumps(payload, ensure_ascii=False)), detail)

    def _cite(self, prefix: str, **values: Any) -> Source:
        """Gives the evidence a short id. The same evidence keeps its id across calls."""
        for source in self.sources.values():
            if (source.kind, source.title, source.text) == (
                values["kind"],
                values["title"],
                values["text"],
            ):
                return source
        source = Source(id=f"{prefix}{len(self.sources) + 1}", **values)
        self.sources[source.id] = source
        return source

    async def _search_docs(self, args: SearchDocs) -> tuple[dict, dict]:
        async with tenant_tx(self.identity) as conn:
            hits = await search(
                conn, args.query, reranker=self.reranker, llm_rerank=self.llm_rerank
            )
        sources = [self._document_source(hit) for hit in hits]
        payload = {"sources": [{"id": s.id, "title": s.title, "text": s.text} for s in sources]}
        detail = {
            "hits": [
                {**hit.summary(), "source_id": source.id}
                for hit, source in zip(hits, sources, strict=True)
            ],
            "flagged": [hit.title for hit in hits if hit.flagged],
        }
        return payload, detail

    def _document_source(self, hit: Hit) -> Source:
        title = f"{hit.title} > {hit.heading}" if hit.heading else hit.title
        return self._cite(
            "D",
            kind="document",
            title=title,
            text=remove_injections(hit.content) if hit.flagged else hit.content,
            document_id=hit.document_id,
            chunk_id=hit.chunk_id,
        )

    async def _query_catalog(self, args: QueryCatalog) -> tuple[dict, dict]:
        async with tenant_tx(self.identity) as conn:
            total, products, help_text = await query_catalog(conn, args)
        sources = [
            self._cite("P", kind="product", title=product["name"], text=product_text(product))
            for product in products
        ]
        payload: dict[str, Any] = {
            "total_matches": total,
            "sources": [{"id": s.id, "title": s.title, "text": s.text} for s in sources],
        }
        return payload | help_text, {"total_matches": total, "products": [s.title for s in sources]}

    async def _get_order(self, args: GetOrder) -> tuple[dict, dict]:
        order_id = args.order_id.strip().upper()
        async with tenant_tx(self.identity) as conn:
            text = await order_text(conn, order_id)
        if text is None:
            return {"sources": [], "note": f"There is no order {order_id}."}, {"found": False}
        source = self._cite("O", kind="order", title=f"Order {order_id}", text=text)
        return (
            {"sources": [{"id": source.id, "title": source.title, "text": source.text}]},
            {"found": True},
        )

    async def _create_ticket(self, args: CreateTicket) -> tuple[dict, dict]:
        if self.pending_action is None:
            await self.propose_ticket(args.summary, args.priority)
        return {"status": "waiting_for_confirmation"}, {"summary": args.summary}

    async def propose_ticket(self, summary: str, priority: str) -> None:
        summary = summary.strip()[:1000] or "Help needed"
        async with tenant_tx(self.identity) as conn:
            row = await fetch_one(
                conn,
                "INSERT INTO pending_actions (tenant_id, user_id, kind, payload) "
                "VALUES (%s, %s, 'create_ticket', %s) RETURNING id",
                (
                    self.identity.tenant_id,
                    self.identity.user_id,
                    Jsonb({"summary": summary, "priority": priority}),
                ),
            )
        assert row
        self.pending_action = PendingAction(id=row["id"], summary=summary, priority=priority)  # type: ignore[arg-type]


# --- read-only lookups, shared with the MCP endpoints -------------------------


async def query_catalog(conn: Conn, args: QueryCatalog) -> tuple[int, list[dict], dict[str, Any]]:
    """Builds the filter from fixed SQL pieces. Values only ever travel as parameters."""
    where: list[str] = ["true"]
    params: list[Any] = []

    def add(clause: str, *values: Any) -> None:
        where.append(clause)
        params.extend(values)

    for word in (args.text or "").split():
        # "tents" should find "Tent": the plural is dropped on both sides.
        stem = word.lower().removesuffix("s") or word.lower()
        add("position(%s in lower(name || ' ' || sku || ' ' || category)) > 0", stem)
    if args.category:
        add("category = %s", args.category.strip().lower())
    if args.brand:
        add("lower(brand) = lower(%s)", args.brand.strip())
    if args.min_price is not None:
        add("price >= %s", Decimal(str(args.min_price)))
    if args.max_price is not None:
        add("price <= %s", Decimal(str(args.max_price)))
    if args.in_stock_only:
        add("stock > 0")
    for spec in args.specs:
        if spec.op == "=":
            add("lower(specs ->> %s) = lower(%s)", spec.name, spec.value.strip())
            continue
        if not re.fullmatch(r"-?\d+(\.\d+)?", spec.value.strip()):
            raise ToolInputError(f"{spec.name} {spec.op} needs a number.")
        # The CASE keeps the cast away from specs that aren't numbers.
        compare = {">=": ">=", "<=": "<="}[spec.op]
        add(
            "CASE WHEN jsonb_typeof(specs -> %s) = 'number' "
            f"THEN (specs ->> %s)::numeric {compare} %s::numeric ELSE false END",
            spec.name,
            spec.name,
            spec.value.strip(),
        )
    order = {"price_asc": "price, sku", "price_desc": "price DESC, sku", "name": "name, sku"}
    rows = await fetch_all(
        conn,
        "SELECT sku, name, category, brand, specs, price, stock, count(*) OVER () AS total "  # noqa: S608
        f"FROM products WHERE {' AND '.join(where)} ORDER BY {order[args.sort]} LIMIT %s",
        [*params, max(1, min(args.limit, 20))],
    )
    if rows:
        return rows[0]["total"], rows, {}
    categories = await fetch_all(
        conn,
        "SELECT category, array_agg(DISTINCT key) AS spec_names FROM products, "
        "LATERAL jsonb_object_keys(specs) AS key GROUP BY category ORDER BY category",
    )
    return 0, [], {"categories": {row["category"]: row["spec_names"] for row in categories}}


def product_text(product: dict) -> str:
    stock = f"{product['stock']} in stock" if product["stock"] else "out of stock"
    specs = ", ".join(f"{name}: {value}" for name, value in product["specs"].items())
    return (
        f"{product['name']}. SKU {product['sku']}. Category {product['category']}. "
        f"Price ${product['price']}. {stock}. {specs}"
    )


def _day(value: date | None) -> str:
    return value.isoformat() if value else "not yet"


async def order_text(conn: Conn, order_id: str) -> str | None:
    """The order as text. The customer's name and email are left out: nobody needs them to
    answer a question, and the model can't leak what it never sees."""
    order = await fetch_one(conn, "SELECT * FROM orders WHERE order_id = %s", (order_id,))
    if order is None:
        return None
    items = await fetch_all(
        conn,
        "SELECT sku, name, quantity, unit_price FROM order_items WHERE order_id = %s ORDER BY line",
        (order_id,),
    )
    lines = "; ".join(
        f"{item['quantity']} x {item['name']} (SKU {item['sku']}) at ${item['unit_price']}"
        for item in items
    )
    return (
        f"Order {order_id}. Status: {order['status']}. Placed on: {order['placed_on']}. "
        f"Shipped on: {_day(order['shipped_on'])}. Delivered on: {_day(order['delivered_on'])}. "
        f"Shipping method: {order['shipping_method']}. "
        f"Tracking number: {order['tracking_number'] or 'none'}. Items: {lines}. "
        f"Total: ${order['total']}"
    )
