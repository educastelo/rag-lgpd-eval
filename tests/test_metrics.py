import pytest

from raglgpd.chunking import Chunk
from raglgpd.metrics import Span, bootstrap, coverage, ndcg, recall, reciprocal_rank


def chunk(start: int, end: int, doc: str = "a") -> Chunk:
    return Chunk(doc, start, end, "x" * (end - start), "")


GOLD = [[Span("a", 100, 200)]]


def test_coverage_uses_the_union():
    assert coverage(GOLD[0][0], [chunk(90, 130), chunk(120, 150)]) == 0.5
    assert coverage(GOLD[0][0], [chunk(0, 500, "b")]) == 0


def test_relevance_does_not_depend_on_chunk_size():
    small = [chunk(100, 150), chunk(150, 200)]
    assert recall(GOLD, small) == recall(GOLD, [chunk(0, 1000)]) == 1


def test_rank_metrics():
    ranked = [chunk(0, 50), chunk(100, 200), chunk(100, 200)]
    assert reciprocal_rank(GOLD, ranked) == 0.5
    assert ndcg(GOLD, ranked) == pytest.approx(0.6309, abs=1e-3)
    assert reciprocal_rank(GOLD, [chunk(0, 50)]) == 0


def test_alternatives_count_once():
    either = [[Span("a", 0, 10), Span("b", 0, 10)]]
    assert recall(either, [chunk(0, 10, "b")]) == 1


def test_bootstrap_is_reproducible_and_ordered():
    first, second = bootstrap([0, 1, 1, 1]), bootstrap([0, 1, 1, 1])
    assert first == second
    assert first["low"] <= first["mean"] <= first["high"]
