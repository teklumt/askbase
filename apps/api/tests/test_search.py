import uuid

import pytest

from askbase.db import tenant_tx
from askbase.ingestion.service import process, register
from askbase.retrieval.search import fuse, search

DOCS = {
    "returns.md": "# Returns\n## Window\nYou have 45 days to send an item back.\n"
    "## Ropes\nClimbing ropes cannot be returned.",
    "shipping.md": "# Shipping\n## Price\nStandard delivery costs $6.95.\n"
    "## Canada\nParcels to Canada cost $22.",
    "codes.md": "# Error codes\n## E-417\nThe pump is blocked. Clean the inlet.",
}


@pytest.fixture
async def shop(acme):
    for name, text in DOCS.items():
        async with tenant_tx(acme.identity) as conn:
            document = await register(conn, acme.identity, "markdown", name, name, text.encode())
        await process(acme.identity, document)
    return acme


def test_fusion_prefers_agreement():
    a, b, c = (uuid.uuid4() for _ in range(3))
    scores = fuse([[a, b], [c, b]])
    assert max(scores, key=scores.__getitem__) == b
    assert scores[a] == scores[c]


@pytest.mark.parametrize("mode", ["vector", "keyword", "hybrid"])
@pytest.mark.parametrize("reranker", ["none", "cross_encoder"])
async def test_every_mode_finds_the_obvious_answer(shop, mode, reranker):
    async with tenant_tx(shop.identity) as conn:
        hits = await search(conn, "can I return a climbing rope?", mode=mode, reranker=reranker)
    assert hits[0].heading == "Ropes"


async def test_keyword_side_catches_exact_codes(shop):
    async with tenant_tx(shop.identity) as conn:
        hits = await search(conn, "E-417", mode="keyword", reranker="none")
    assert hits[0].title == "Error codes"


async def test_vector_side_catches_paraphrases(shop):
    async with tenant_tx(shop.identity) as conn:
        hits = await search(conn, "postage up north", mode="vector", reranker="none")
    assert hits[0].title == "Shipping"


@pytest.mark.parametrize(
    "query", ["", "   ", "the", "'; DROP TABLE chunks; --", "a:b & !c | (d", "\x00", "é漢字🙂"]
)
async def test_odd_queries_are_harmless(shop, query):
    async with tenant_tx(shop.identity) as conn:
        assert isinstance(await search(conn, query), list)


async def test_search_never_crosses_tenants(shop, globex):
    async with tenant_tx(globex.identity) as conn:
        for mode in ("vector", "keyword", "hybrid"):
            assert await search(conn, "climbing ropes", mode=mode) == []
