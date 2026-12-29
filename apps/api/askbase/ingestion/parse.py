"""Turns an uploaded file or a web page into Markdown text."""

import asyncio
import io
import ipaddress
import re
import socket
from urllib.parse import urljoin, urlsplit

import httpx
from bs4 import BeautifulSoup
from markdownify import markdownify
from pypdf import PdfReader
from pypdf.errors import PyPdfError

MAX_REDIRECTS = 4
MAX_PDF_PAGES = 500


class IngestError(Exception):
    """A problem worth showing to the person who uploaded the document."""


def parse_markdown(raw: bytes) -> str:
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise IngestError("This file isn't UTF-8 text.") from error


def parse_pdf(raw: bytes) -> str:
    try:
        reader = PdfReader(io.BytesIO(raw))
        if len(reader.pages) > MAX_PDF_PAGES:
            raise IngestError(f"PDFs can have up to {MAX_PDF_PAGES} pages.")
        pages = [page.extract_text() or "" for page in reader.pages]
    except (PyPdfError, ValueError, KeyError) as error:
        raise IngestError("This PDF can't be read. It may be damaged or locked.") from error
    text = "\n\n".join(_unwrap(page) for page in pages).strip()
    if not text:
        raise IngestError("This PDF has no text in it. Scanned pages need OCR first.")
    return text


def _unwrap(page: str) -> str:
    """Joins wrapped lines back into paragraphs, and marks short title-like lines as headings."""
    blocks: list[str] = []
    buffer: list[str] = []

    def flush() -> None:
        if buffer:
            blocks.append(" ".join(buffer))
            buffer.clear()

    for line in (raw.strip() for raw in page.splitlines()):
        ended = not buffer or buffer[-1].endswith((".", "!", "?", ":"))
        title_like = 3 < len(line) < 60 and line[0].isupper() and line[-1] not in ".,;:!?"
        if not line:
            flush()
        elif title_like and ended and len(line.split()) <= 8:
            flush()
            blocks.append(f"## {line}")
        else:
            buffer.append(line)
    flush()
    return "\n\n".join(blocks)


def parse_html(raw: bytes) -> tuple[str, str]:
    """Returns (page title, Markdown)."""
    soup = BeautifulSoup(raw, "html.parser")
    title = soup.title.get_text(strip=True) if soup.title else ""
    for tag in soup(["script", "style", "nav", "header", "footer", "aside", "form", "noscript"]):
        tag.decompose()
    main = soup.find("main") or soup.find("article") or soup.body or soup
    text = markdownify(str(main), heading_style="ATX", strip=["img", "a"])
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if not text:
        raise IngestError("No readable text was found on that page.")
    return title, text


async def _public_address(host: str, port: int) -> str:
    """Resolves a host and refuses anything that isn't on the public internet."""
    try:
        infos = await asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (socket.gaierror, UnicodeError) as error:
        raise IngestError("That address can't be found.") from error
    addresses = [ipaddress.ip_address(info[4][0]) for info in infos]
    if not addresses or not all(address.is_global for address in addresses):
        raise IngestError("Only pages on the public internet can be added.")
    return str(addresses[0])


async def fetch_url(
    url: str, max_bytes: int, transport: httpx.AsyncBaseTransport | None = None
) -> bytes:
    """Downloads a page without letting it reach internal services (SSRF).

    Each redirect is checked again, and the connection goes to the exact address that was
    checked, so a DNS answer that changes in between makes no difference.
    """
    async with httpx.AsyncClient(timeout=20, trust_env=False, transport=transport) as client:
        for _ in range(MAX_REDIRECTS + 1):
            parts = urlsplit(url)
            if parts.scheme not in ("http", "https") or not parts.hostname:
                raise IngestError("Enter a full http or https address.")
            try:
                port = parts.port or (443 if parts.scheme == "https" else 80)
            except ValueError as error:
                raise IngestError("That address has an invalid port.") from error
            address = await _public_address(parts.hostname, port)
            target = httpx.URL(url).copy_with(host=address)
            request = client.build_request(
                "GET",
                target,
                headers={"Host": parts.netloc.rpartition("@")[2], "User-Agent": "Askbase"},
                extensions={"sni_hostname": parts.hostname},
            )
            try:
                response = await client.send(request, stream=True)
                try:
                    if response.is_redirect:
                        url = urljoin(url, response.headers["location"])
                        continue
                    if response.status_code != 200:
                        raise IngestError(f"The page answered with HTTP {response.status_code}.")
                    if "html" not in response.headers.get("content-type", ""):
                        raise IngestError("That address isn't a web page.")
                    body = bytearray()
                    async for block in response.aiter_bytes():
                        body += block
                        if len(body) > max_bytes:
                            raise IngestError("That page is too large.")
                    return bytes(body)
                finally:
                    await response.aclose()
            except httpx.HTTPError as error:
                raise IngestError("The page couldn't be downloaded.") from error
    raise IngestError("The page redirects too many times.")
