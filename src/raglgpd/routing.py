"""Decide which documents a question is about, from the laws it names.

A question comparing two laws has one vector, and the law whose wording is closer to it can take
every place in the context. Searching each side separately guarantees room for both. The decision
is a list of names and not a model: it costs nothing and its mistakes can be read here.
"""

from __future__ import annotations

import re

from raglgpd.bm25 import fold

BRAZIL = (
    "lgpd",
    "guia_agentes",
    "guia_seguranca",
    "guia_cookies",
    "guia_legitimo_interesse",
    "guia_encarregado",
)
EUROPE = ("ai_act",)

# Matched on lowercase text without accents.
_NAMES = {
    BRAZIL: r"\blgpd\b|\banpd\b|lei geral de protecao|\b13\.?709\b|\bbrasil\b|\bbrasileir[ao]s?\b",
    EUROPE: r"\bai act\b|2024/1689|\bregulamento (europeu|(da|de|sobre) (ia|inteligencia))\b"
    r"|\bue\b|\beuropa\b|\beuropei?[ao]s?\b|\beuropeu\b",
}


def sides(question: str) -> list[tuple[str, ...]]:
    """Return the groups of documents named by the question, or nothing when none is named."""
    folded = fold(question)
    return [docs for docs, pattern in _NAMES.items() if re.search(pattern, folded)]
