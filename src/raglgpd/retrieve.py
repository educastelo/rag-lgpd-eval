"""Retrieval pipeline: dense, BM25, hybrid (RRF) and optional reranking."""

from __future__ import annotations

import hashlib
from collections.abc import Collection, Sequence
from dataclasses import dataclass

import numpy as np
from qdrant_client import QdrantClient, models

from raglgpd.bm25 import BM25
from raglgpd.chunking import Chunk, chunk_corpus
from raglgpd.config import EMBED_REVISION, QDRANT_URL
from raglgpd.ingest import Document
from raglgpd.models import Embedder, Reranker

CANDIDATES = 30
RRF_K = 60


@dataclass(frozen=True)
class RetrievalConfig:
    """One row of the ablation table."""

    name: str
    strategy: str = "fixed"
    size: int = 200
    header: bool = False
    mode: str = "dense"
    rerank: bool = False


def rrf(rankings: Sequence[Sequence[int]], k: int = RRF_K) -> list[int]:
    """Reciprocal rank fusion. Uses ranks only, so the two score scales need no calibration."""
    scores: dict[int, float] = {}
    for ranking in rankings:
        for rank, item in enumerate(ranking, start=1):
            scores[item] = scores.get(item, 0.0) + 1.0 / (k + rank)
    return sorted(scores, key=lambda item: (-scores[item], item))


class Retriever:
    """Index for one configuration."""

    def __init__(
        self,
        corpus: dict[str, Document],
        config: RetrievalConfig,
        embedder: Embedder,
        reranker: Reranker | None = None,
    ) -> None:
        self.config = config
        self.embedder = embedder
        self.reranker = reranker
        self.chunks: list[Chunk] = chunk_corpus(corpus, config.strategy, config.size, config.header)
        self.texts = [f"{c.header}\n{c.text}" if c.header else c.text for c in self.chunks]
        self.bm25 = BM25(self.texts) if config.mode in ("bm25", "hybrid") else None
        self.client: QdrantClient | None = None
        if config.mode != "bm25":
            self._index_vectors()

    def _index_vectors(self) -> None:
        # The in-process client scans exactly, and so does a server at this size (its HNSW index
        # only starts above 10k vectors), so evaluation and app return the same ranking.
        self.client = QdrantClient(url=QDRANT_URL) if QDRANT_URL else QdrantClient(":memory:")
        # The name depends on the content, and the model, so neither can hit a stale index.
        digest = hashlib.sha256("\x00".join([EMBED_REVISION, *self.texts]).encode()).hexdigest()[
            :12
        ]
        self.collection = f"chunks_{digest}"
        if self.client.collection_exists(self.collection):
            if self.client.count(self.collection).count == len(self.texts):
                return
            self.client.delete_collection(self.collection)
        vectors = self.embedder.encode_cached(self.texts)
        self.client.create_collection(
            self.collection,
            vectors_config=models.VectorParams(
                size=vectors.shape[1], distance=models.Distance.COSINE
            ),
        )
        for i in range(0, len(vectors), 256):
            self.client.upsert(
                self.collection,
                points=[
                    models.PointStruct(
                        id=j,
                        vector=vectors[j].tolist(),
                        payload={"doc": self.chunks[j].doc_id, "label": self.chunks[j].label},
                    )
                    for j in range(i, min(i + 256, len(vectors)))
                ],
            )

    def _dense(
        self, vector: np.ndarray, limit: int, docs: Collection[str] | None = None
    ) -> list[int]:
        assert self.client is not None
        only = None
        if docs is not None:
            condition = models.FieldCondition(key="doc", match=models.MatchAny(any=sorted(docs)))
            only = models.Filter(must=[condition])
        hits = self.client.query_points(
            self.collection, query=vector.tolist(), limit=limit, query_filter=only
        )
        return [int(p.id) for p in hits.points]

    def candidates(
        self,
        query: str,
        vector: np.ndarray | None = None,
        docs: Collection[str] | None = None,
    ) -> list[int]:
        """First-stage ranking, before any reranking, optionally limited to some documents."""
        if docs is not None and self.bm25 is not None:
            raise ValueError("search limited to some documents is only implemented for vectors")
        rankings = []
        if self.config.mode != "bm25":
            if vector is None:
                vector = self.embedder.encode([query])[0]
            rankings.append(self._dense(vector, CANDIDATES, docs))
        if self.bm25 is not None:
            rankings.append(self.bm25.search(query, CANDIDATES))
        return rankings[0] if len(rankings) == 1 else rrf(rankings)[:CANDIDATES]

    def search(
        self,
        query: str,
        vector: np.ndarray | None = None,
        docs: Collection[str] | None = None,
    ) -> list[Chunk]:
        """Ranked chunks for a query."""
        ids = self.candidates(query, vector, docs)
        if self.config.rerank and self.reranker is not None and ids:
            scores = self.reranker.score(query, [self.texts[i] for i in ids])
            ids = [i for _, i in sorted(zip(scores, ids, strict=True), key=lambda p: -p[0])]
        return [self.chunks[i] for i in ids]


def take_budget(chunks: Sequence[Chunk], max_words: int) -> list[Chunk]:
    """Keep top chunks until the word budget is spent.

    Comparing chunk sizes at the same k rewards large chunks simply for carrying more text. A
    word budget is what the LLM context really costs, so it is the fair comparison.
    """
    kept: list[Chunk] = []
    used = 0
    for chunk in chunks:
        if kept and used + chunk.words > max_words:
            break
        kept.append(chunk)
        used += chunk.words
    return kept
