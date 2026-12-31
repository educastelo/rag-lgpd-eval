"""Small BM25 index.

Written here instead of imported because the only subtle part is the Portuguese tokenizer, and
the scoring is a few lines of numpy over a corpus of about two thousand chunks.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter, defaultdict

import numpy as np

STOPWORDS = frozenset(
    [
        "a",
        "o",
        "as",
        "os",
        "um",
        "uma",
        "uns",
        "umas",
        "de",
        "do",
        "da",
        "dos",
        "das",
        "em",
        "no",
        "na",
        "nos",
        "nas",
        "por",
        "pelo",
        "pela",
        "pelos",
        "pelas",
        "para",
        "com",
        "sem",
        "e",
        "ou",
        "que",
        "se",
        "ao",
        "aos",
        "à",
        "às",
        "é",
        "ser",
        "são",
        "foi",
        "como",
        "mais",
        "mas",
        "não",
        "qual",
        "quais",
        "quando",
        "quem",
        "seu",
        "sua",
        "seus",
        "suas",
        "esse",
        "essa",
        "este",
        "esta",
        "isso",
        "isto",
        "ele",
        "ela",
        "eles",
        "elas",
        "entre",
        "sobre",
        "até",
        "há",
    ]
)


def fold(text: str) -> str:
    """Lowercase and strip accents, so "titular é" and "TITULAR E" compare equal."""
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


_FOLDED_STOPWORDS = frozenset(fold(w) for w in STOPWORDS)


def tokenize(text: str) -> list[str]:
    """Split into folded tokens with a light plural strip.

    A full stemmer merges legal terms that must stay apart (controlador/controle), so only the
    plural "s" is removed.
    """
    tokens = re.findall(r"[a-z0-9]+", fold(text))
    return [
        t[:-1] if len(t) > 4 and t.endswith("s") else t
        for t in tokens
        if t not in _FOLDED_STOPWORDS
    ]


class BM25:
    """Okapi BM25 with the usual k1 and b defaults (not tuned)."""

    def __init__(self, texts: list[str], k1: float = 1.2, b: float = 0.75) -> None:
        self.size = len(texts)
        postings: dict[str, list[tuple[int, int]]] = defaultdict(list)
        lengths = np.zeros(self.size)
        for i, text in enumerate(texts):
            counts = Counter(tokenize(text))
            lengths[i] = sum(counts.values())
            for term, count in counts.items():
                postings[term].append((i, count))
        norm = k1 * (1 - b + b * lengths / max(lengths.mean(), 1.0))
        self._postings: dict[str, tuple[np.ndarray, np.ndarray]] = {}
        for term, entries in postings.items():
            ids = np.array([i for i, _ in entries])
            tf = np.array([c for _, c in entries], dtype=float)
            idf = np.log(1 + (self.size - len(ids) + 0.5) / (len(ids) + 0.5))
            self._postings[term] = (ids, idf * tf * (k1 + 1) / (tf + norm[ids]))

    def search(self, query: str, limit: int) -> list[int]:
        """Return chunk positions ordered by score; chunks sharing no term are left out."""
        scores = np.zeros(self.size)
        for term in tokenize(query):
            if term in self._postings:
                ids, weights = self._postings[term]
                scores[ids] += weights
        order = np.argsort(-scores, kind="stable")[:limit]
        return [int(i) for i in order if scores[i] > 0]
