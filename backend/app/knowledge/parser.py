"""Markdown -> (title, sections) by heading hierarchy, and section-bounded chunking."""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field

CHUNK_SIZE = 900
CHUNK_OVERLAP = 120
PREAMBLE_SECTION = "Pendahuluan"
SECTION_SEPARATOR = " > "

_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
_FENCE = re.compile(r"^\s*(```|~~~)")


@dataclass
class Section:
    path: str
    level: int
    text: str


@dataclass
class ParsedDocument:
    title: str
    sections: list[Section] = field(default_factory=list)


@dataclass(frozen=True)
class Chunk:
    index: int
    section: str
    content: str

    @property
    def token_count(self) -> int:
        return len(self.content.split())


def normalize_text(raw: str) -> str:
    """Line endings normalised so the content hash does not depend on the checkout."""
    return raw.replace("\r\n", "\n").replace("\r", "\n").lstrip("\ufeff")


def content_hash(text: str) -> str:
    return hashlib.sha256(normalize_text(text).encode("utf-8")).hexdigest()


def version_of(hash_hex: str) -> str:
    return hash_hex[:12]


def parse_markdown(text: str, *, fallback_title: str = "Untitled") -> ParsedDocument:
    """H1 = document title; H2..H6 build the section path ("3. Replenishment review > Checks")."""
    title: str | None = None
    stack: list[tuple[int, str]] = []
    sections: list[Section] = []
    buf: list[str] = []
    in_fence = False

    def flush() -> None:
        body = "\n".join(buf).strip()
        buf.clear()
        if not body:
            return
        path = SECTION_SEPARATOR.join(h for _, h in stack) if stack else PREAMBLE_SECTION
        level = stack[-1][0] if stack else 1
        sections.append(Section(path=path, level=level, text=body))

    for line in normalize_text(text).split("\n"):
        if _FENCE.match(line):
            in_fence = not in_fence
            buf.append(line)
            continue
        m = None if in_fence else _HEADING.match(line)
        if not m:
            buf.append(line)
            continue
        level, heading = len(m.group(1)), m.group(2).strip()
        flush()
        if level == 1:
            if title is None:
                title = heading
            stack.clear()
            continue
        while stack and stack[-1][0] >= level:
            stack.pop()
        stack.append((level, heading))
    flush()
    return ParsedDocument(title=title or fallback_title, sections=sections)


def _split_long(paragraph: str, size: int) -> list[str]:
    """Split an over-long paragraph on sentence, then word, boundaries."""
    parts: list[str] = []
    current = ""
    for sentence in re.split(r"(?<=[.!?])\s+", paragraph):
        if len(sentence) > size:
            words = sentence.split()
            for w in words:
                if current and len(current) + 1 + len(w) > size:
                    parts.append(current)
                    current = w
                else:
                    current = f"{current} {w}".strip()
            continue
        if current and len(current) + 1 + len(sentence) > size:
            parts.append(current)
            current = sentence
        else:
            current = f"{current} {sentence}".strip()
    if current:
        parts.append(current)
    return parts


def _tail(text: str, overlap: int) -> str:
    if overlap <= 0 or len(text) <= overlap:
        return text if overlap > 0 else ""
    cut = text[-overlap:]
    space = cut.find(" ")
    return cut[space + 1:] if 0 <= space < len(cut) - 1 else cut


def chunk_section(text: str, *, size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[str]:
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    pieces: list[str] = []
    for p in paragraphs:
        pieces.extend(_split_long(p, size) if len(p) > size else [p])
    chunks: list[str] = []
    current = ""
    for piece in pieces:
        if current and len(current) + 2 + len(piece) > size:
            chunks.append(current)
            prefix = _tail(current, overlap)
            current = f"{prefix}\n\n{piece}" if prefix else piece
            if len(current) > size + overlap:
                current = piece
        else:
            current = f"{current}\n\n{piece}" if current else piece
    if current:
        chunks.append(current)
    return chunks


def chunk_document(doc: ParsedDocument, *, size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[Chunk]:
    out: list[Chunk] = []
    for section in doc.sections:
        for content in chunk_section(section.text, size=size, overlap=overlap):
            out.append(Chunk(index=len(out), section=section.path, content=content))
    return out
