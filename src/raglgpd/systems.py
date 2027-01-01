"""Complete systems: everything that shapes an answer, under one name.

`baseline` and `v1` are the two systems published with version 1 and must not change. The
experiments of version 2 each change one thing relative to the system named in `compared_with`.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from dataclasses import dataclass, replace

import httpx
import numpy as np

from raglgpd.check import SYSTEM_CHECK, Check, apply, check_schema, examine
from raglgpd.chunking import Chunk
from raglgpd.config import LLM_URL
from raglgpd.evaluate import BUDGET_WORDS, CONFIGS
from raglgpd.generate import SYSTEM_V2, Answer, Prompt, answer, schema
from raglgpd.ingest import Document
from raglgpd.retrieve import RetrievalConfig, Retriever, take_budget
from raglgpd.routing import sides

QWEN3 = "Qwen3-8B-Q4_K_M.gguf"
QWEN35 = "Qwen3.5-9B-Q5_K_M.gguf"
GEMMA4 = "gemma-4-12b-it-Q4_K_M.gguf"
MINISTRAL = "Ministral-3-14B-Instruct-2512-Q4_K_M.gguf"


# The prompt of version 1.
PUBLISHED = Prompt()


@dataclass(frozen=True)
class System:
    """One system. The defaults are those of version 1."""

    name: str
    retrieval: RetrievalConfig
    compared_with: str = ""
    corpus: str = "v1"
    model: str = QWEN3
    prompt: Prompt = PUBLISHED
    budget: int = BUDGET_WORDS
    # "" searches everything at once; "split" searches each law separately when a question names
    # both; "filter" also limits the search to the only law a question names.
    routing: str = ""
    # Policy of the second look, see `check.apply`. Empty means no second look.
    check: str = ""

    def fingerprint(self) -> str:
        """Hash of the settings and texts that shape an answer, to refuse mixed result files."""
        parts = [
            replace(self, compared_with="").__repr__(),
            json.dumps(schema(1, self.prompt.max_statements), sort_keys=True),
            SYSTEM_CHECK + json.dumps(check_schema(1), sort_keys=True) if self.check else "",
        ]
        return hashlib.sha256("\x00".join(parts).encode()).hexdigest()[:16]

    def retrieve(
        self, retriever: Retriever, question: str, vector: np.ndarray | None = None
    ) -> list[Chunk]:
        """Passages for the prompt, within the word budget."""
        named = sides(question) if self.routing else []
        if len(named) > 1:
            # Each side gets half, so a comparison costs the model no more than a simple question.
            share = self.budget // len(named)
            return [
                chunk
                for docs in named
                for chunk in take_budget(retriever.search(question, vector, docs), share)
            ]
        docs = named[0] if named and self.routing == "filter" else None
        return take_budget(retriever.search(question, vector, docs), self.budget)

    def respond(
        self, question: str, sources: Sequence[Chunk], corpus: dict[str, Document]
    ) -> tuple[Answer, Answer, Check | None]:
        """Return the final answer, the draft and the verdicts of the second look."""
        draft = answer(question, sources, corpus, self.prompt)
        if not self.check or not draft.answerable:
            return draft, draft, None
        verdicts = examine(question, draft, corpus, self.prompt.suffix)
        return apply(draft, verdicts, self.check), draft, verdicts


def served_model() -> str:
    """File name of the model loaded by the LLM server."""
    response = httpx.get(f"{LLM_URL}/v1/models", timeout=30)
    response.raise_for_status()
    return str(response.json()["data"][0]["id"]).rsplit("/", 1)[-1]


def _retrieval(name: str) -> RetrievalConfig:
    return next(c for c, _ in CONFIGS if c.name == name)


BASELINE = System("baseline", _retrieval("baseline"))
V1 = System("v1", _retrieval("structural+header+rerank"), "baseline")

# For models other than Qwen3, which do not know its "/no_think" switch.
PLAIN = Prompt(suffix="")
FLEXIBLE = Prompt(SYSTEM_V2, 8, "", 1600)

EXPERIMENTS = [
    replace(V1, name="v1+corpus", compared_with="v1", corpus="v2"),
    replace(V1, name="v1+split", compared_with="v1", routing="split"),
    replace(V1, name="v1+filter", compared_with="v1", routing="filter"),
    replace(V1, name="v1+no-rerank", compared_with="v1", retrieval=_retrieval("structural+header")),
    replace(V1, name="v1+budget", compared_with="v1", budget=1800),
    replace(
        V1, name="v1+flexible", compared_with="v1", prompt=replace(FLEXIBLE, suffix=" /no_think")
    ),
    replace(V1, name="v1+check", compared_with="v1", check="support+subject+question"),
    replace(V1, name="v1+qwen3.5", compared_with="v1", model=QWEN35, prompt=PLAIN),
    replace(V1, name="v1+gemma4", compared_with="v1", model=GEMMA4, prompt=PLAIN),
    replace(V1, name="v1+ministral", compared_with="v1", model=MINISTRAL, prompt=PLAIN),
]
# The four changes that helped on their own, together, with each generator.
COMBINED = replace(
    V1,
    name="combined",
    compared_with="v1",
    corpus="v2",
    routing="split",
    prompt=replace(FLEXIBLE, suffix=" /no_think"),
    check="support+subject+question",
)
EXPERIMENTS += [
    COMBINED,
    *(
        replace(
            COMBINED, name=f"combined+{name}", compared_with="combined", model=m, prompt=FLEXIBLE
        )
        for name, m in (("gemma4", GEMMA4), ("qwen3.5", QWEN35), ("ministral", MINISTRAL))
    ),
]
# The configuration of version 2, chosen on the 60 development questions and frozen before the new
# test. Reasons and rejected options are in results/dev/README.md.
V2 = replace(COMBINED, name="v2", compared_with="v1", model=GEMMA4, prompt=FLEXIBLE)
EXPERIMENTS.append(
    # Whether the slowest step still earns its place once everything else has changed.
    replace(V2, name="v2-no-rerank", compared_with="v2", retrieval=_retrieval("structural+header"))
)
SYSTEMS = {s.name: s for s in [BASELINE, V1, V2, *EXPERIMENTS]}
