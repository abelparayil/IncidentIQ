"""Split runbook text into overlapping chunks, keeping exact source text."""

import re
from dataclasses import dataclass

from langchain_text_splitters import RecursiveCharacterTextSplitter

CHUNK_SIZE = 900  # characters, not tokens
CHUNK_OVERLAP = 120

_HEADING = re.compile(r"^#{1,6}[ \t]+(.+)$", re.MULTILINE)


@dataclass(frozen=True)
class Chunk:
    text: str
    section_label: str | None


def split_text(content: str) -> list[Chunk]:
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP,
        # Tried in order: paragraphs, lines, sentences, words, then single characters.
        separators=["\n\n", "\n", ". ", " ", ""],
        keep_separator="end",
        add_start_index=True,
    )
    headings = [(match.start(), match[1].strip()) for match in _HEADING.finditer(content)]
    chunks = []
    for piece in splitter.create_documents([content]):
        start = piece.metadata["start_index"]
        # The nearest heading at or before the chunk's first character.
        label = next((title for position, title in reversed(headings) if position <= start), None)
        chunks.append(Chunk(piece.page_content, label[:200] if label else None))
    # A heading split from its long paragraph holds no evidence; section_label already keeps it.
    return [chunk for chunk in chunks if _HEADING.sub("", chunk.text).strip()] or chunks
