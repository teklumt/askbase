"""Hybrid search: vector similarity and BM25, merged with reciprocal rank fusion, then reranked.

`tenant_id` never appears in these queries. Row-level security adds that filter.
"""

from collections.abc import Awaitable, Callable
from dataclasses import asdict, dataclass
from typing import Any, Literal
from uuid import UUID

import numpy as np

from askbase.config import get_settings
from askbase.db import Conn, fetch_all
from askbase.retrieval.local_models import cross_encode, embed_query

Mode = Literal["vector", "keyword", "hybrid"]
Reranker = Literal["none", "cross_encoder", "llm"]
LlmRerank = Callable[[str, list[str]], Awaitable[list[float]]]

CANDIDATES = 20  # taken from each retriever
RRF_K = 60  # the usual constant: large enough that rank 1 and rank 2 stay close
RERANK_LIMIT = 20

# A plain scan, on purpose. For the size of one tenant (up to tens of thousands of chunks)
# it takes milliseconds and is exact. An HNSW index filters by tenant only after it has
# picked its neighbours, so a small tenant could get too few results. docs/decisions.md
# says when to change this.
VECTOR_SQL = """
SELECT id, 1 - (embedding <=> %(vector)s) AS score
FROM chunks ORDER BY embedding <=> %(vector)s LIMIT %(limit)s
"""

# BM25 (k1 = 1.2, b = 0.75) over the tenant's own chunks. Postgres' ts_rank ignores how
# rare a word is, so "the return policy for ropes" would rank on "return" as much as "ropes".
KEYWORD_SQL = """
WITH terms AS (
    SELECT DISTINCT unnest(tsvector_to_array(to_tsvector('english', %(query)s))) AS term
),
stats AS (
    SELECT count(*)::float AS total, avg(length(tsv))::float AS average FROM chunks
),
matches AS (
    SELECT c.id, t.term, length(c.tsv) AS size,
           (SELECT cardinality(l.positions) FROM unnest(c.tsv) l WHERE l.lexeme = t.term) AS tf
    FROM terms t JOIN chunks c ON c.tsv @@ quote_literal(t.term)::tsquery
),
frequency AS (
    SELECT term, count(*)::float AS df FROM matches GROUP BY term
)
SELECT m.id,
       sum(ln(1 + (s.total - f.df + 0.5) / (f.df + 0.5))
           * m.tf * 2.2 / (m.tf + 1.2 * (0.25 + 0.75 * m.size / s.average))) AS score
FROM matches m JOIN frequency f USING (term) CROSS JOIN stats s
GROUP BY m.id ORDER BY score DESC, m.id LIMIT %(limit)s
"""


@dataclass
class Hit:
    chunk_id: UUID
    document_id: UUID
    title: str
    heading: str
    content: str
    flagged: bool
    score: float
    # Where each retriever placed it (1 is best), for the trace panel.
    vector_rank: int | None = None
    keyword_rank: int | None = None

    def summary(self) -> dict[str, Any]:
        data = asdict(self)
        del data["content"]
        return data | {"chunk_id": str(self.chunk_id), "document_id": str(self.document_id)}


def fuse(rankings: list[list[UUID]]) -> dict[UUID, float]:
    """Reciprocal rank fusion. Uses positions only, so the two score scales never mix."""
    scores: dict[UUID, float] = {}
    for ranking in rankings:
        for position, chunk_id in enumerate(ranking, start=1):
            scores[chunk_id] = scores.get(chunk_id, 0.0) + 1 / (RRF_K + position)
    return scores


async def search(
    conn: Conn,
    query: str,
    *,
    limit: int = 6,
    mode: Mode = "hybrid",
    reranker: Reranker | None = None,
    llm_rerank: LlmRerank | None = None,
) -> list[Hit]:
    query = query.strip().replace("\x00", "")[:1000]
    if not query:
        return []
    reranker = reranker or get_settings().reranker

    by_vector: list[UUID] = []
    by_keyword: list[UUID] = []
    if mode != "keyword":
        vector: np.ndarray = await embed_query(query)
        rows = await fetch_all(conn, VECTOR_SQL, {"vector": vector, "limit": CANDIDATES})
        by_vector = [row["id"] for row in rows]
    if mode != "vector":
        rows = await fetch_all(conn, KEYWORD_SQL, {"query": query, "limit": CANDIDATES})
        by_keyword = [row["id"] for row in rows]

    scores = fuse([by_vector, by_keyword])
    ranked = sorted(scores, key=lambda chunk_id: scores[chunk_id], reverse=True)
    keep = ranked[: RERANK_LIMIT if reranker != "none" else limit]
    rows = await fetch_all(
        conn,
        "SELECT id AS chunk_id, document_id, title, heading, content, flagged "
        "FROM chunks WHERE id = ANY(%s)",
        (keep,),
    )
    found = {row["chunk_id"]: row for row in rows}
    hits = [
        Hit(
            **found[chunk_id],
            score=scores[chunk_id],
            vector_rank=by_vector.index(chunk_id) + 1 if chunk_id in by_vector else None,
            keyword_rank=by_keyword.index(chunk_id) + 1 if chunk_id in by_keyword else None,
        )
        for chunk_id in keep
        if chunk_id in found
    ]

    if reranker != "none" and hits:
        passages = [f"{hit.title}. {hit.heading}. {hit.content}" for hit in hits]
        if reranker == "llm" and llm_rerank is not None:
            new_scores = await llm_rerank(query, passages)
        else:
            new_scores = await cross_encode(query, passages)
        for hit, score in zip(hits, new_scores, strict=True):
            hit.score = score
        hits.sort(key=lambda hit: hit.score, reverse=True)
    return hits[:limit]
