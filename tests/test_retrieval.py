import numpy as np

from raglgpd.bm25 import BM25, tokenize
from raglgpd.chunking import chunk_corpus
from raglgpd.retrieve import RetrievalConfig, Retriever, rrf, take_budget


class FakeEmbedder:
    """Bag of letters: enough to index and query without downloading a model."""

    def encode(self, texts):
        rows = [[t.lower().count(c) + 0.01 for c in "abcdefghijklmnopqrstuvwxyz"] for t in texts]
        array = np.array(rows, dtype=np.float32)
        return array / np.linalg.norm(array, axis=1, keepdims=True)

    encode_cached = encode


class ReverseReranker:
    def score(self, query, texts):
        return [float("faturamento" in t) for t in texts]


def test_chunks_are_exact_ranges(corpus):
    for strategy in ("fixed", "structural"):
        for chunk in chunk_corpus(corpus, strategy, 5):
            assert corpus[chunk.doc_id].text[chunk.start : chunk.end] == chunk.text


def test_fixed_chunks_cover_every_word(corpus):
    chunks = [c for c in chunk_corpus(corpus, "fixed", 4) if c.doc_id == "law"]
    covered = {i for c in chunks for i in range(c.start, c.end)}
    text = corpus["law"].text
    assert all(i in covered for i, ch in enumerate(text) if not ch.isspace())


def test_structural_never_crosses_units(corpus):
    chunks = chunk_corpus(corpus, "structural", 100, header=True)
    assert [c.label for c in chunks] == ["art. 1º", "art. 2º", "p. 3"]
    assert chunks[1].header == "Lei, art. 2º (Multa)"


def test_tokenizer_folds_accents_and_plurals():
    assert tokenize("Os TITULARES e a decisão") == ["titulare", "decisao"]


def test_bm25_ranks_and_skips_unrelated():
    index = BM25(["multa por infração", "cookies de terceiros", "multa multa grave"])
    assert set(index.search("multas", 5)) == {0, 2}
    assert index.search("xyz", 5) == []


def test_rrf_rewards_agreement():
    assert rrf([[1, 2, 3], [3, 1, 4]])[:2] == [1, 3]


def test_modes_and_rerank(corpus):
    for mode in ("dense", "bm25", "hybrid"):
        config = RetrievalConfig("t", "structural", 50, False, mode, True)
        found = Retriever(corpus, config, FakeEmbedder(), ReverseReranker()).search("multa anual")
        assert found[0].label == "art. 2º"


def test_budget_keeps_at_least_one(corpus):
    chunks = chunk_corpus(corpus, "structural", 100)
    assert len(take_budget(chunks, 1)) == 1
    assert len(take_budget(chunks, 1000)) == 3
