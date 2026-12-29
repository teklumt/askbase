"""Structure-aware chunking.

A document is split at its headings first. A section that fits in one chunk stays whole,
with its heading path attached. A longer section is split between paragraphs, table rows or
sentences, and the end of each piece is repeated at the start of the next one.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass

HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*$")
SENTENCE = re.compile(r"(?<=[.!?])\s+")


@dataclass(frozen=True)
class Chunk:
    heading: str
    content: str
    token_count: int


def split_sections(text: str) -> list[tuple[str, str]]:
    """Returns (heading path, body) for each heading. The level-1 title is left out."""
    sections: list[tuple[str, str]] = []
    path: list[tuple[int, str]] = []
    body: list[str] = []
    fenced = False

    def flush() -> None:
        content = "\n".join(body).strip()
        if content:
            heading = " > ".join(name for level, name in path if level > 1)
            sections.append((heading, content))
        body.clear()

    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            fenced = not fenced
        match = None if fenced else HEADING.match(line)
        if match:
            flush()
            level = len(match[1])
            path = [entry for entry in path if entry[0] < level] + [(level, match[2])]
        else:
            body.append(line.rstrip())
    flush()
    return sections


def document_title(text: str) -> str | None:
    for line in text.splitlines():
        match = HEADING.match(line)
        if match and len(match[1]) == 1:
            return match[2]
    return None


def _units(text: str, limit: int, count: Callable[[str], int]) -> list[tuple[str, str]]:
    """Pieces no longer than `limit`, each with the separator that goes before it."""
    units: list[tuple[str, str]] = []
    for paragraph in re.split(r"\n\s*\n", text):
        if count(paragraph) <= limit:
            units.append(("\n\n", paragraph))
            continue
        lines = paragraph.split("\n")
        parts, separator = (lines, "\n") if len(lines) > 1 else (SENTENCE.split(paragraph), " ")
        for index, part in enumerate(parts):
            before = "\n\n" if index == 0 else separator
            if count(part) <= limit:
                units.append((before, part))
                continue
            words = part.split()
            step = max(1, limit // 3)  # a word is rarely more than three tokens
            for start in range(0, len(words), step):
                units.append((before if start == 0 else " ", " ".join(words[start : start + step])))
    return units


def chunk_text(
    title: str, text: str, limit: int, overlap: int, count: Callable[[str], int]
) -> list[Chunk]:
    chunks: list[Chunk] = []
    for heading, body in split_sections(text):
        # The title and heading are embedded with each chunk, so they use up part of the limit.
        room = max(64, limit - count(f"{title}\n{heading}\n"))
        current: list[tuple[str, str]] = []

        def render(units: list[tuple[str, str]]) -> str:
            return "".join(sep + unit for sep, unit in units).strip()

        def emit(units: list[tuple[str, str]], heading: str = heading) -> None:
            content = render(units)
            if content:
                chunks.append(Chunk(heading, content, count(content)))

        for unit in _units(body, room, count):
            if current and count(render([*current, unit])) > room:
                emit(current)
                tail: list[tuple[str, str]] = []
                for previous in reversed(current):
                    if count(render([previous, *tail])) > overlap:
                        break
                    tail.insert(0, previous)
                # Never let the repeated part push out the new part.
                current = tail if count(render([*tail, unit])) <= room else []
            current.append(unit)
        emit(current)
    return chunks


def embedding_text(title: str, heading: str, content: str) -> str:
    return "\n".join(part for part in (title, heading, content) if part)
