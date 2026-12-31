"""Embedding and reranking models, with a disk cache keyed by content."""

from __future__ import annotations

import gc
import hashlib
import json
from collections.abc import Sequence
from typing import Any

import numpy as np

from raglgpd.config import (
    CACHE_DIR,
    DEVICE,
    EMBED_MODEL,
    EMBED_REVISION,
    RERANK_MODEL,
    RERANK_REVISION,
    THREADS,
)


class Embedder:
    """bge-m3 dense vectors. The model is loaded only when something is not cached."""

    def __init__(self) -> None:
        self._model: Any = None

    def encode(self, texts: Sequence[str]) -> np.ndarray:
        """Return unit-length vectors."""
        if self._model is None:
            import torch
            from sentence_transformers import SentenceTransformer

            torch.set_num_threads(THREADS)
            self._model = SentenceTransformer(EMBED_MODEL, revision=EMBED_REVISION, device=DEVICE)
            # Longer inputs cost quadratic time; the largest chunk tested is far below this.
            self._model.max_seq_length = 1024
        return np.asarray(
            self._model.encode(
                list(texts),
                batch_size=8,
                normalize_embeddings=True,
                show_progress_bar=len(texts) > 99,
            ),
            dtype=np.float32,
        )

    def encode_cached(self, texts: Sequence[str]) -> np.ndarray:
        """Like `encode`, storing each batch on disk so an interrupted run resumes."""
        folder = CACHE_DIR / "embeddings"
        folder.mkdir(parents=True, exist_ok=True)
        parts = []
        for i in range(0, len(texts), 256):
            batch = list(texts[i : i + 256])
            key = hashlib.sha256(json.dumps([EMBED_REVISION, batch]).encode()).hexdigest()[:24]
            path = folder / f"{key}.npy"
            if not path.exists():
                np.save(path, self.encode(batch))
            parts.append(np.load(path))
        return np.concatenate(parts)

    def close(self) -> None:
        """Free about 2 GB before the reranker is loaded."""
        self._model = None
        gc.collect()


class Reranker:
    """bge-reranker-v2-m3 cross-encoder."""

    def __init__(self) -> None:
        self._model: Any = None

    def score(self, query: str, texts: Sequence[str]) -> list[float]:
        """Relevance between 0 and 1 for each text."""
        if self._model is None:
            import torch
            from sentence_transformers import CrossEncoder

            torch.set_num_threads(THREADS)
            self._model = CrossEncoder(
                RERANK_MODEL, revision=RERANK_REVISION, device=DEVICE, max_length=1024
            )
        scores = self._model.predict([(query, t) for t in texts], batch_size=8)
        return [float(s) for s in scores]
