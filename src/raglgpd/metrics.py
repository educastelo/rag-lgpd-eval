"""Retrieval metrics defined on text overlap, plus bootstrap intervals.

A question has one or more pieces of evidence. Each piece has one or more alternative spans
(the same rule may be stated in the law and quoted in a guide); finding any of them counts.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import NamedTuple

import numpy as np

from raglgpd.chunking import Chunk

MIN_COVERAGE = 0.5


class Span(NamedTuple):
    """Character range in a document."""

    doc_id: str
    start: int
    end: int


Evidence = list[Span]


def coverage(span: Span, chunks: Sequence[Chunk]) -> float:
    """Fraction of the gold span covered by the union of the chunks."""
    ranges = sorted(
        (max(c.start, span.start), min(c.end, span.end))
        for c in chunks
        if c.doc_id == span.doc_id and c.start < span.end and c.end > span.start
    )
    covered, position = 0, span.start
    for start, end in ranges:
        covered += max(0, end - max(start, position))
        position = max(position, end)
    return covered / (span.end - span.start)


def found(evidence: Evidence, chunks: Sequence[Chunk]) -> bool:
    """Tell whether any alternative span is at least half covered."""
    return any(coverage(span, chunks) >= MIN_COVERAGE for span in evidence)


def recall(evidences: Sequence[Evidence], chunks: Sequence[Chunk]) -> float:
    """Fraction of the evidence pieces found in the given chunks."""
    return sum(found(e, chunks) for e in evidences) / len(evidences)


def first_hits(evidences: Sequence[Evidence], ranked: Sequence[Chunk]) -> list[int | None]:
    """Rank (from 1) at which each piece of evidence becomes covered."""
    hits: list[int | None] = []
    for evidence in evidences:
        hits.append(
            next((k for k in range(1, len(ranked) + 1) if found(evidence, ranked[:k])), None)
        )
    return hits


def reciprocal_rank(evidences: Sequence[Evidence], ranked: Sequence[Chunk]) -> float:
    """1/rank of the first evidence found."""
    ranks = [r for r in first_hits(evidences, ranked) if r is not None]
    return 1.0 / min(ranks) if ranks else 0.0


def ndcg(evidences: Sequence[Evidence], ranked: Sequence[Chunk], k: int = 10) -> float:
    """NDCG where each piece of evidence gives gain 1 once, at the rank that completes it.

    Overlapping chunks that repeat known evidence earn nothing. The ideal ranking completes one
    piece per rank; a single chunk completing several can exceed it, hence the cap at 1.
    """
    gain = sum(1 / math.log2(r + 1) for r in first_hits(evidences, ranked[:k]) if r is not None)
    ideal = sum(1 / math.log2(i + 2) for i in range(min(k, len(evidences))))
    return min(1.0, gain / ideal)


def bootstrap(values: Sequence[float], rounds: int = 10_000, seed: int = 13) -> dict[str, float]:
    """Mean with a 95% percentile interval, resampling questions."""
    data = np.asarray(values, dtype=float)
    if not len(data):
        return {"mean": math.nan, "low": math.nan, "high": math.nan, "n": 0}
    picks = np.random.default_rng(seed).integers(0, len(data), size=(rounds, len(data)))
    means = data[picks].mean(axis=1)
    low, high = np.percentile(means, [2.5, 97.5])
    return {
        "mean": float(data.mean()),
        "low": float(low),
        "high": float(high),
        "n": len(data),
    }
