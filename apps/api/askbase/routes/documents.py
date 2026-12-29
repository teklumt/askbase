from pathlib import PurePath
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, File, HTTPException, UploadFile
from pydantic import AnyHttpUrl, BaseModel

from askbase.auth import Owner, User
from askbase.catalog import CatalogError, parse_catalog, replace_catalog
from askbase.config import get_settings
from askbase.db import fetch_all, fetch_one, tenant_tx
from askbase.ingestion.service import bump_kb_version, register
from askbase.ingestion.worker import enqueue

router = APIRouter(tags=["documents"])
TYPES = {".md": "markdown", ".markdown": "markdown", ".txt": "markdown", ".pdf": "pdf"}


class UrlSource(BaseModel):
    url: AnyHttpUrl


async def _read(file: UploadFile) -> bytes:
    limit = get_settings().max_upload_bytes
    raw = await file.read(limit + 1)
    if len(raw) > limit:
        raise HTTPException(413, f"Files can be up to {limit // 1024 // 1024} MB.")
    if not raw:
        raise HTTPException(422, "This file is empty.")
    return raw


@router.get("/documents")
async def list_documents(user: User) -> list[dict]:
    async with tenant_tx(user) as conn:
        return await fetch_all(
            conn,
            "SELECT id, title, source_type, source_key, status, error, chunk_count, flagged, "
            "updated_at FROM documents ORDER BY title",
        )


@router.post("/documents/upload", status_code=202)
async def upload(file: Annotated[UploadFile, File()], owner: Owner) -> dict:
    name = PurePath(file.filename or "").name
    source_type = TYPES.get(PurePath(name).suffix.lower())
    if source_type is None:
        raise HTTPException(415, "Upload a PDF, Markdown or text file.")
    raw = await _read(file)
    async with tenant_tx(owner) as conn:
        document_id = await register(conn, owner, source_type, name, PurePath(name).stem, raw)
    await enqueue(owner, document_id)
    return {"id": document_id, "status": "queued"}


@router.post("/documents/url", status_code=202)
async def add_url(body: UrlSource, owner: Owner) -> dict:
    url = str(body.url)
    async with tenant_tx(owner) as conn:
        document_id = await register(conn, owner, "url", url, url, None)
    await enqueue(owner, document_id)
    return {"id": document_id, "status": "queued"}


@router.get("/documents/{document_id}")
async def read_document(document_id: UUID, user: User) -> dict:
    async with tenant_tx(user) as conn:
        document = await fetch_one(
            conn,
            "SELECT id, title, source_type, source_key, status, flagged, updated_at "
            "FROM documents WHERE id = %s",
            (document_id,),
        )
        chunks = await fetch_all(
            conn,
            "SELECT id, heading, content, flagged FROM chunks WHERE document_id = %s ORDER BY ord",
            (document_id,),
        )
    if document is None:
        raise HTTPException(404, "This document doesn't exist.")
    return {**document, "chunks": chunks}


@router.delete("/documents/{document_id}", status_code=204)
async def delete_document(document_id: UUID, owner: Owner) -> None:
    async with tenant_tx(owner) as conn:
        await conn.execute("DELETE FROM documents WHERE id = %s", (document_id,))
        await bump_kb_version(conn)


@router.get("/catalog")
async def catalog_summary(user: User) -> list[dict]:
    async with tenant_tx(user) as conn:
        return await fetch_all(
            conn,
            "SELECT category, count(*) AS products, count(*) FILTER (WHERE stock > 0) AS in_stock, "
            "min(price)::float AS min_price, max(price)::float AS max_price "
            "FROM products GROUP BY category ORDER BY category",
        )


@router.post("/catalog/import")
async def import_catalog(file: Annotated[UploadFile, File()], owner: Owner) -> dict[str, int]:
    try:
        products = parse_catalog(await _read(file))
    except CatalogError as error:
        raise HTTPException(422, str(error)) from error
    async with tenant_tx(owner) as conn:
        await replace_catalog(conn, owner, products)
    return {"products": len(products)}
