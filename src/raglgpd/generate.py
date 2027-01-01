"""Answer generation with a local LLM: every statement carries a source and a literal quote.

The JSON schema is turned into a grammar by llama.cpp, so the model cannot produce a statement
without a source number, nor cite a source that was not given to it. What the grammar cannot
guarantee (that the source supports the statement) is what the evaluation measures.
"""

from __future__ import annotations

import json
import re
import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

import httpx

from raglgpd.bm25 import fold
from raglgpd.chunking import Chunk
from raglgpd.config import LLM_URL
from raglgpd.ingest import Document

REFUSAL = "Não encontrei resposta para essa pergunta nos documentos consultados."
# Different from a refusal: here nobody knows whether the documents have the answer.
UNREADABLE = "O modelo não conseguiu concluir a resposta. Tente reformular a pergunta."

SYSTEM = """Você responde perguntas sobre a LGPD, guias da ANPD e o Regulamento Europeu de IA \
usando SOMENTE as fontes numeradas fornecidas.

Regras:
1. Se as fontes não contêm a informação pedida, devolva "answerable": false e "statements": []. \
Não use conhecimento próprio e não responda a uma pergunta parecida. Se as fontes mostram que a \
resposta é "não", isso é uma resposta, não uma recusa.
2. Se contêm, devolva "answerable": true e só as afirmações necessárias para responder, em geral \
1 ou 2, no máximo 3. A primeira responde à pergunta. Não acrescente temas vizinhos.
3. Em cada afirmação, "source" é o número da fonte que a sustenta e "quote" é um trecho curto \
copiado literalmente dessa fonte (até 30 palavras).
4. Não confunda a lei brasileira com o regulamento europeu; diga a qual norma cada afirmação \
se refere.
5. Responda em português do Brasil."""


# Version 2 of the rules. Two differences: the number of statements follows the question instead of
# stopping at three, and a comparison must cover both sides.
SYSTEM_V2 = """Você responde perguntas sobre a LGPD, guias da ANPD e o Regulamento Europeu de IA \
(AI Act) usando SOMENTE as fontes numeradas fornecidas.

Regras:
1. Se as fontes não contêm a informação pedida, devolva "answerable": false e "statements": []. \
Não use conhecimento próprio e não responda a uma pergunta parecida. Se as fontes mostram que a \
resposta é "não", isso é uma resposta, não uma recusa.
2. Se contêm, devolva "answerable": true e só as afirmações necessárias para responder. A primeira \
responde à pergunta. Uma pergunta simples pede 1 ou 2 afirmações. Se a pergunta pede uma lista, \
dê todos os itens que a fonte traz; se compara normas ou papéis, dê ao menos uma afirmação para \
cada lado. Inclua condições e exceções que mudam a resposta. Não acrescente temas vizinhos.
3. Em cada afirmação, "source" é o número da fonte que a sustenta e "quote" é um trecho curto \
copiado literalmente dessa fonte (até 30 palavras).
4. Não confunda a lei brasileira com o regulamento europeu; diga a qual norma cada afirmação \
se refere.
5. Responda em português do Brasil."""


@dataclass(frozen=True)
class Prompt:
    """What the generator is told. The default is version 1, whose results are published."""

    system: str = SYSTEM
    max_statements: int = 3
    # A switch that only Qwen3 understands; other models would read it as part of the question.
    suffix: str = " /no_think"
    max_tokens: int = 900


@dataclass
class Statement:
    """One claim of the answer. `quote_ok` tells whether the quote is really in the source."""

    text: str
    source: int
    quote: str
    quote_ok: bool = False


@dataclass
class Answer:
    """Structured answer. `sources` are the chunks shown to the model, numbered from 1."""

    answerable: bool
    statements: list[Statement]
    sources: list[Chunk]
    seconds: float = 0.0
    usage: dict[str, int] = field(default_factory=dict)

    @property
    def text(self) -> str:
        """Readable answer with inline source numbers."""
        if self.usage.get("truncated"):
            return UNREADABLE
        if not self.answerable:
            return REFUSAL
        return " ".join(f"{s.text} [{s.source}]" for s in self.statements)

    @property
    def cited(self) -> list[Chunk]:
        """Chunks cited at least once."""
        return [self.sources[i - 1] for i in sorted({s.source for s in self.statements})]


def schema(n_sources: int, max_statements: int = 3) -> dict[str, Any]:
    """JSON schema limiting citations to the sources in the prompt."""
    statement = {
        "type": "object",
        "properties": {
            "text": {"type": "string", "maxLength": 600},
            "source": {"type": "integer", "enum": list(range(1, n_sources + 1))},
            "quote": {"type": "string", "maxLength": 400},
        },
        "required": ["text", "source", "quote"],
        "additionalProperties": False,
    }
    return {
        "type": "object",
        "properties": {
            "answerable": {"type": "boolean"},
            "statements": {"type": "array", "items": statement, "maxItems": max_statements},
        },
        "required": ["answerable", "statements"],
        "additionalProperties": False,
    }


# A quote shorter than this proves nothing: almost any passage contains the word "dados".
MIN_QUOTE_WORDS = 3
NEGATIONS = {"nao", "nem", "sem", "nunca", "jamais"}


def _letters(text: str) -> str:
    # "5º" and "5.º" are the same article in Brazilian and European spelling.
    folded = re.sub(r"(\d)\.?o\b", r"\1", fold(text))
    return " ".join(re.findall(r"[a-z0-9]+", folded))


def quote_in_source(quote: str, source: str) -> bool:
    """Literal check that ignores case, accents and punctuation.

    An ellipsis splits the quote into parts that must appear in the same order. A part that starts
    right after a negation is rejected, because dropping the "não" reverses the rule.
    """
    parts = [_letters(p) for p in re.split(r"\(?\.\.\.\)?|…|\[\.\.\.\]", quote)]
    parts = [p for p in parts if p]
    if sum(len(p.split()) for p in parts) < MIN_QUOTE_WORDS:
        return False
    haystack = f" {_letters(source)} "
    position = 0
    for part in parts:
        while True:
            found = haystack.find(f" {part} ", position)
            if found < 0:
                return False
            position = found + len(part) + 1
            before = haystack[:found].split()
            if not before or before[-1] not in NEGATIONS:
                break
    return True


# Function words shorter than this carry no subject; longer words are compared by their beginning
# so that "comunicar" matches "comunicação".
STEM = 5


def weak_support(statement: str, source: str) -> bool:
    """Warn when a statement shares few content words, or a number is missing from its source.

    A cheap alert for the page, not a metric and not a proof: it notices a quote about another
    subject, and cannot notice a rule turned upside down with the same words.
    """
    stems = {w[:STEM] for w in _letters(statement).split() if len(w) >= STEM}
    available = {w[:STEM] for w in _letters(source).split()}
    if not stems:
        return True
    return len(stems & available) / len(stems) < 0.5 or bool(unsupported_numbers(statement, source))


def numbers(text: str) -> set[str]:
    """Numbers in a canonical form: "R$ 50.000.000,00", "50 milhões", "35 000 000" and "7 %"."""
    joined = re.sub(r"(?<=\d)[. ](?=\d{3}\b)", "", text)
    found = set()
    for number, scale in re.findall(r"(\d+(?:,\d+)?)(?:\s+(milh[ãa]o|milh[õo]es|mil)\b)?", joined):
        value = float(number.replace(",", "."))
        value *= 1_000 if scale == "mil" else 1_000_000 if scale else 1
        found.add(f"{value:.6f}".rstrip("0").rstrip("."))
    return found


def unsupported_numbers(statement: str, source: str) -> list[str]:
    """Numbers stated but absent from the cited source.

    Article numbers count too: a wrong one is exactly the error a reader would not notice.
    """
    return sorted(numbers(statement) - numbers(source))


def build_prompt(
    question: str,
    chunks: Sequence[Chunk],
    corpus: dict[str, Document],
    suffix: str = " /no_think",
) -> str:
    """Build the user message: numbered sources first, question last."""
    blocks = [
        f"[{i}] {corpus[c.doc_id].short}, {c.label}\n{c.text}" for i, c in enumerate(chunks, 1)
    ]
    return "FONTES\n\n" + "\n\n".join(blocks) + f"\n\nPERGUNTA: {question}{suffix}"


def chat(
    messages: list[dict[str, str]],
    json_schema: dict[str, Any],
    max_tokens: int = 900,
    url: str = LLM_URL,
    # A long answer takes many minutes on a slow CPU, and giving up would waste all of it.
    timeout: float = 1800,
) -> tuple[dict[str, Any], dict[str, int]]:
    """Call the llama.cpp OpenAI-compatible endpoint with greedy decoding."""
    response = httpx.post(
        f"{url}/v1/chat/completions",
        timeout=timeout,
        json={
            "messages": messages,
            "temperature": 0,
            "seed": 13,
            "max_tokens": max_tokens,
            "chat_template_kwargs": {"enable_thinking": False},
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "reply", "strict": True, "schema": json_schema},
            },
        },
    )
    response.raise_for_status()
    body = response.json()
    # llama.cpp can return a null content; it is handled like any other unreadable reply.
    content = body["choices"][0]["message"].get("content") or ""
    return json.loads(content), body.get("usage", {})


def answer(
    question: str,
    chunks: Sequence[Chunk],
    corpus: dict[str, Document],
    prompt: Prompt | None = None,
) -> Answer:
    """Generate a cited answer, or a refusal."""
    prompt = prompt or Prompt()
    sources = list(chunks)
    if not sources:
        return Answer(False, [], [])
    started = time.perf_counter()
    try:
        reply, usage = chat(
            [
                {"role": "system", "content": prompt.system},
                {"role": "user", "content": build_prompt(question, sources, corpus, prompt.suffix)},
            ],
            schema(len(sources), prompt.max_statements),
            prompt.max_tokens,
        )
    except json.JSONDecodeError:
        # The token limit can cut the JSON. An answer that cannot be checked is not shown.
        reply, usage = {"answerable": False, "statements": []}, {"truncated": 1}
    statements = [Statement(s["text"], s["source"], s["quote"]) for s in reply["statements"]]
    for s in statements:
        s.quote_ok = quote_in_source(s.quote, sources[s.source - 1].text)
    # "Answerable" with nothing stated has no citation, so it is treated as a refusal.
    answerable = bool(reply["answerable"] and statements)
    return Answer(
        answerable,
        statements if answerable else [],
        sources,
        time.perf_counter() - started,
        usage,
    )
