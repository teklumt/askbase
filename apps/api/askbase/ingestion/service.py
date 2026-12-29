"""Queueing and processing of documents."""

import hashlib
import logging
from uuid import UUID

from askbase.config import get_settings
from askbase.db import Conn, Identity, fetch_one, tenant_tx
from askbase.guardrails import has_injection
from askbase.ingestion import parse
from askbase.ingestion.chunk import chunk_text, document_title, embedding_text
from askbase.retrieval.local_models import count_tokens, embed_passages

log = logging.getLogger(__name__)

# Part of the content hash, so changing how chunks are made re-processes old documents.
PIPELINE_VERSION = "1"


async def register(
    conn: Conn, identity: Identity, source_type: str, source_key: str, title: str, raw: bytes | None
) -> UUID:
    """Creates the document, or points an existing one with the same source at the new content."""
    row = await fetch_one(
        conn,
        """
        INSERT INTO documents (tenant_id, title, source_type, source_key, raw)
        VALUES (%s, %s, %s, %s, %s)
        ON CONFLICT (tenant_id, source_key) DO UPDATE
            SET raw = excluded.raw, source_type = excluded.source_type,
                status = 'queued', error = NULL, updated_at = now()
        RETURNING id
        """,
        (identity.tenant_id, title, source_type, source_key, raw),
    )
    assert row
    return row["id"]


async def bump_kb_version(conn: Conn) -> None:
    """Makes every cached answer of this tenant stale."""
    await conn.execute("UPDATE tenants SET kb_version = kb_version + 1")


async def process(identity: Identity, document_id: UUID) -> str:
    """Parses, chunks, embeds and stores one document. Safe to run twice."""
    async with tenant_tx(identity) as conn:
        document = await fetch_one(
            conn,
            "UPDATE documents SET status = 'processing' WHERE id = %s "
            "RETURNING title, source_type, source_key, raw, content_hash",
            (document_id,),
        )
    if document is None:
        return "gone"
    try:
        return await _process(identity, document_id, document)
    except Exception as error:
        known = isinstance(error, parse.IngestError)
        if not known:
            log.exception("ingestion failed for document %s", document_id)
        message = str(error) if known else "Something went wrong while reading this document."
        async with tenant_tx(identity) as conn:
            await conn.execute(
                "UPDATE documents SET status = 'failed', error = %s WHERE id = %s",
                (message, document_id),
            )
        return "failed"


async def _process(identity: Identity, document_id: UUID, document: dict) -> str:
    settings = get_settings()
    title = document["title"]
    if document["source_type"] == "url":
        page = await parse.fetch_url(document["source_key"], settings.max_upload_bytes)
        page_title, text = parse.parse_html(page)
        title = page_title or title
    elif document["source_type"] == "pdf":
        text = parse.parse_pdf(bytes(document["raw"]))
    else:
        text = parse.parse_markdown(bytes(document["raw"]))
    title = (document_title(text) or title)[:200]

    # Postgres text can't hold NUL characters, and PDFs sometimes contain them.
    text = text.replace("\x00", "")
    content_hash = hashlib.sha256(f"{PIPELINE_VERSION}\n{title}\n{text}".encode()).hexdigest()
    if content_hash == document["content_hash"]:
        async with tenant_tx(identity) as conn:
            await conn.execute(
                "UPDATE documents SET status = 'ready' WHERE id = %s", (document_id,)
            )
        return "unchanged"

    chunks = chunk_text(
        title, text, settings.chunk_tokens, settings.chunk_overlap_tokens, count_tokens
    )
    if not chunks:
        raise parse.IngestError("This document has no text.")
    vectors = await embed_passages([embedding_text(title, c.heading, c.content) for c in chunks])

    # The old chunks go and the new ones arrive in one transaction, so a search never sees
    # half a document or two versions of it.
    async with tenant_tx(identity) as conn:
        await conn.execute("DELETE FROM chunks WHERE document_id = %s", (document_id,))
        async with conn.cursor() as cursor:
            await cursor.executemany(
                "INSERT INTO chunks (tenant_id, document_id, ord, title, heading, content, "
                "token_count, flagged, embedding) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
                [
                    (
                        identity.tenant_id,
                        document_id,
                        position,
                        title,
                        chunk.heading,
                        chunk.content,
                        chunk.token_count,
                        has_injection(chunk.content),
                        vector,
                    )
                    for position, (chunk, vector) in enumerate(zip(chunks, vectors, strict=True))
                ],
            )
        await conn.execute(
            "UPDATE documents SET status = 'ready', title = %s, content_hash = %s, "
            "chunk_count = %s, flagged = %s, error = NULL, updated_at = now() WHERE id = %s",
            (
                title,
                content_hash,
                len(chunks),
                any(has_injection(c.content) for c in chunks),
                document_id,
            ),
        )
        await bump_kb_version(conn)
    return "indexed"
