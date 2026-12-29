"""The read-only tools over HTTP. The MCP server calls these with a tenant's API key."""

import json
from typing import Any

from fastapi import APIRouter, HTTPException

from askbase.agent.tools import GetOrder, QueryCatalog, SearchDocs, Toolbox
from askbase.auth import AnyIdentity
from askbase.db import Identity
from askbase.limits import LimitReached, check_rate
from askbase.llm.base import ToolCall

router = APIRouter(prefix="/tools", tags=["tools"])


async def _run(identity: Identity, name: str, arguments: dict[str, Any]) -> Any:
    try:
        await check_rate(identity)
    except LimitReached as error:
        raise HTTPException(429, str(error)) from error
    # The cross-encoder keeps these calls free of model costs, whatever RERANKER says.
    toolbox = Toolbox(identity, reranker="cross_encoder")
    result = (await toolbox.run(ToolCall("http", name, arguments))).result
    if result.is_error:
        raise HTTPException(422, result.content)
    return json.loads(result.content)


@router.post("/search_docs")
async def search_docs(body: SearchDocs, identity: AnyIdentity) -> Any:
    return await _run(identity, "search_docs", body.model_dump())


@router.post("/query_catalog")
async def query_catalog(body: QueryCatalog, identity: AnyIdentity) -> Any:
    return await _run(identity, "query_catalog", body.model_dump())


@router.post("/get_order")
async def get_order(body: GetOrder, identity: AnyIdentity) -> Any:
    return await _run(identity, "get_order", body.model_dump())
