"""Chunking strategies. Every chunk is a character range of a document."""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass

from raglgpd.ingest import Document


@dataclass(frozen=True)
class Chunk:
    """A retrievable passage. `header` is indexed only when the configuration asks for it."""

    doc_id: str
    start: int
    end: int
    text: str
    label: str
    header: str = ""

    @property
    def words(self) -> int:
        """Length in words, used for the context budget."""
        return len(self.text.split())


def _make(doc: Document, start: int, end: int, header: bool) -> Chunk:
    units = doc.units_in(start, end)
    names = [u.label for u in units]
    label = names[0] if len(names) == 1 else f"{names[0]} a {names[-1]}" if names else ""
    title = next((u.title for u in units if u.title), "")
    prefix = f"{doc.short}, {label}" + (f" ({title})" if title else "")
    return Chunk(doc.id, start, end, doc.text[start:end], label, prefix if header else "")


def fixed(doc: Document, size: int, header: bool = False) -> Iterator[Chunk]:
    """Slide a window of `size` words with 20% overlap, ignoring the document structure."""
    words = [m.span() for m in re.finditer(r"\S+", doc.text)]
    step = max(1, size - size // 5)
    for first in range(0, len(words), step):
        last = min(first + size, len(words)) - 1
        yield _make(doc, words[first][0], words[last][1], header)
        if last == len(words) - 1:
            break


def structural(doc: Document, size: int, header: bool = False) -> Iterator[Chunk]:
    """Pack whole paragraphs up to `size` words without crossing an article or page.

    A paragraph longer than `size` stays whole: cutting a legal clause in half is the very
    thing this strategy is meant to avoid.
    """
    for unit in doc.units:
        start, end, count = unit.start, unit.start, 0
        for match in re.finditer(r"[^\n]+", doc.text[unit.start : unit.end]):
            length = len(match.group().split())
            if count and count + length > size:
                yield _make(doc, start, end, header)
                start, count = unit.start + match.start(), 0
            end = unit.start + match.end()
            count += length
        if count:
            yield _make(doc, start, end, header)


def chunk_corpus(
    corpus: dict[str, Document], strategy: str, size: int, header: bool = False
) -> list[Chunk]:
    """Chunk every document with the named strategy."""
    split = {"fixed": fixed, "structural": structural}[strategy]
    return [chunk for doc in corpus.values() for chunk in split(doc, size, header)]
