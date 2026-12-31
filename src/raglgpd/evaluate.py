"""Retrieval experiments: one change at a time over the baseline.

Tuning questions are used for every decision. `--split test` is meant to run once, at the end;
it refuses to overwrite an existing result.
"""

from __future__ import annotations

import json
import time
from collections.abc import Sequence
from typing import Any

import numpy as np

from raglgpd.config import CACHE_DIR, RERANK_REVISION, RESULTS
from raglgpd.dataset import Question, load_questions, load_split
from raglgpd.download import verify_corpus
from raglgpd.ingest import load
from raglgpd.metrics import bootstrap, ndcg, recall, reciprocal_rank
from raglgpd.models import Embedder, Reranker
from raglgpd.retrieve import RetrievalConfig, Retriever, take_budget

# A multiple of every fixed size tested (100, 200, 400). With 1000, 400-word chunks could only use
# 800 words and looked worse than they are.
BUDGET_WORDS = 1200
BASELINE = "baseline"

# Each group changes one thing. Every row states what it is compared with, because "hybrid on
# structural chunks" says nothing about hybrid unless its reference uses the same chunks.
CONFIGS: list[tuple[RetrievalConfig, str]] = [
    (RetrievalConfig("baseline"), ""),
    (RetrievalConfig("size-100", size=100), "baseline"),
    (RetrievalConfig("size-400", size=400), "baseline"),
    (RetrievalConfig("structural", strategy="structural"), "baseline"),
    (RetrievalConfig("structural+header", strategy="structural", header=True), "structural"),
    (RetrievalConfig("bm25-only", mode="bm25"), "baseline"),
    (RetrievalConfig("hybrid", mode="hybrid"), "baseline"),
    (RetrievalConfig("rerank", rerank=True), "baseline"),
    (RetrievalConfig("hybrid+rerank", mode="hybrid", rerank=True), "hybrid"),
    (
        RetrievalConfig("structural+header+hybrid", "structural", 200, True, "hybrid"),
        "structural+header",
    ),
    (
        RetrievalConfig("structural+header+rerank", "structural", 200, True, "dense", True),
        "structural+header",
    ),
    (
        RetrievalConfig("all", "structural", 200, True, "hybrid", True),
        "structural+header+hybrid",
    ),
]
METRICS = ["recall@budget", "recall@5", "recall@10", "mrr", "ndcg@10"]


class CachedReranker(Reranker):
    """Stores scores on disk: cross-encoding on CPU is the slowest step of the ablation."""

    def __init__(self) -> None:
        super().__init__()
        self._path = CACHE_DIR / f"rerank-{RERANK_REVISION[:12]}.json"
        self._cache: dict[str, float] = (
            json.loads(self._path.read_text()) if self._path.exists() else {}
        )
        self.seconds: list[float] = []

    def score(self, query: str, texts: Sequence[str]) -> list[float]:
        """Score only the pairs never seen before."""
        keys = [f"{query}\x00{t}" for t in texts]
        new = [i for i, k in enumerate(keys) if k not in self._cache]
        if new:
            started = time.perf_counter()
            for i, s in zip(new, super().score(query, [texts[i] for i in new]), strict=True):
                self._cache[keys[i]] = s
            if len(new) == len(texts):
                self.seconds.append(time.perf_counter() - started)
            # Written aside and renamed: an interruption must not leave half a file.
            self._path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self._path.with_suffix(".tmp")
            temporary.write_text(json.dumps(self._cache, ensure_ascii=False))
            temporary.replace(self._path)
        return [self._cache[k] for k in keys]


def score_question(q: Question, ranked: list[Any], budget: int = BUDGET_WORDS) -> dict[str, float]:
    """All retrieval metrics for one answerable question."""
    return {
        "recall@budget": recall(q.evidence, take_budget(ranked, budget)),
        "recall@5": recall(q.evidence, ranked[:5]),
        "recall@10": recall(q.evidence, ranked[:10]),
        "mrr": reciprocal_rank(q.evidence, ranked),
        "ndcg@10": ndcg(q.evidence, ranked),
    }


def run(split: str, budget: int = BUDGET_WORDS) -> None:
    """Run every configuration on one split and save per-question scores."""
    if split == "test" and budget != BUDGET_WORDS:
        raise ValueError("other budgets are for the tuning split only")
    suffix = "" if budget == BUDGET_WORDS else f"_budget{budget}"
    target = RESULTS / f"retrieval_{split}{suffix}.json"
    if split == "test" and target.exists():
        raise FileExistsError("the test split was already used; refusing to run it again")
    verify_corpus()
    corpus = load()
    wanted = set(load_split()[split])
    questions = [q for q in load_questions(corpus) if q.id in wanted and q.answerable]
    embedder, reranker = Embedder(), CachedReranker()
    vectors = embedder.encode_cached([q.question for q in questions])

    # Two passes: index everything first, then rerank, so both models never share memory.
    retrievers = [Retriever(corpus, config, embedder, reranker) for config, _ in CONFIGS]
    embedder.close()
    rows: dict[str, Any] = {}
    for retriever, (config, reference) in zip(retrievers, CONFIGS, strict=True):
        scores = {
            q.id: score_question(q, retriever.search(q.question, vectors[i]), budget)
            for i, q in enumerate(questions)
        }
        rows[config.name] = {
            "config": config.__dict__,
            "compared_with": reference,
            "chunks": len(retriever.chunks),
            "per_question": scores,
            "summary": {m: bootstrap([s[m] for s in scores.values()]) for m in METRICS},
        }
        if reference:
            # Paired difference: both rows answered the same questions, so resampling the
            # differences is far more sensitive than comparing two separate intervals.
            base = rows[reference]["per_question"]
            rows[config.name]["delta"] = {
                m: bootstrap([scores[i][m] - base[i][m] for i in scores]) for m in METRICS
            }
        line = "  ".join(f"{m}={rows[config.name]['summary'][m]['mean']:.3f}" for m in METRICS)
        print(f"{config.name:26s} {line}", flush=True)
    RESULTS.mkdir(exist_ok=True)
    result = {
        "split": split,
        "questions": len(questions),
        "budget_words": budget,
        "rerank_seconds_p50": float(np.median(reranker.seconds)) if reranker.seconds else None,
        "rows": rows,
    }
    target.write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
