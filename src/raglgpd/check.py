"""Take a second look at a drafted answer: does each cited passage carry its statement.

Most wrong answers of version 1 cited a real passage about something else: a limitation period for
fines of the European AI Office became the period to sue over a data leak. The quote check cannot
see that, because the quote exists. Here the same local model reads each statement next to its
passage, with nothing else to write, and can only remove statements or refuse; it never adds text.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field, replace
from typing import Any

from raglgpd.generate import Answer, chat
from raglgpd.ingest import Document

SYSTEM_CHECK = """Você confere respostas sobre leis e guias antes de serem publicadas. Recebe uma \
PERGUNTA e afirmações, cada uma com o TRECHO citado. Use somente os trechos.

1. "asked": diga em uma frase o que a pergunta pede: qual norma, quem, qual situação e que tipo de \
informação (prazo, valor, nome, regra).
2. Para cada afirmação, na ordem:
- "passage_about": diga em uma frase de que norma, sujeito e situação o trecho trata.
- "same_subject": true se o trecho trata da mesma norma, do mesmo sujeito e da mesma situação da \
pergunta. Um trecho sobre outra norma, outro procedimento ou outra pessoa é false. Um trecho com a \
regra geral que abrange o caso da pergunta é true.
- "supported": true se o trecho diz o que a afirmação diz, inclusive números, condições e negações.
3. "answers_question": true se as afirmações dão a informação pedida. É false se só tratam de tema \
vizinho ou se só dizem que a informação não consta. Uma resposta "não" apoiada em uma regra dos \
trechos é uma resposta: true."""


@dataclass
class Check:
    """Verdicts of the second look, kept with the answer so that a removal can be explained."""

    statements: list[dict[str, Any]]
    answers_question: bool
    seconds: float = 0.0
    usage: dict[str, int] = field(default_factory=dict)


def check_schema(count: int) -> dict[str, Any]:
    """One verdict per statement. The description comes before the verdict, so it can inform it."""
    verdict = {
        "type": "object",
        "properties": {
            "passage_about": {"type": "string", "maxLength": 300},
            "same_subject": {"type": "boolean"},
            "supported": {"type": "boolean"},
        },
        "required": ["passage_about", "same_subject", "supported"],
        "additionalProperties": False,
    }
    return {
        "type": "object",
        "properties": {
            "asked": {"type": "string", "maxLength": 300},
            "statements": {
                "type": "array",
                "items": verdict,
                "minItems": count,
                "maxItems": count,
            },
            "answers_question": {"type": "boolean"},
        },
        "required": ["asked", "statements", "answers_question"],
        "additionalProperties": False,
    }


def examine(question: str, draft: Answer, corpus: dict[str, Document], suffix: str = "") -> Check:
    """Ask the model for its verdicts on a drafted answer."""
    blocks = []
    for number, s in enumerate(draft.statements, 1):
        chunk = draft.sources[s.source - 1]
        blocks.append(
            f"AFIRMAÇÃO {number}: {s.text}\n"
            f"TRECHO {number} ({corpus[chunk.doc_id].short}, {chunk.label}): {chunk.text}"
        )
    started = time.perf_counter()
    try:
        reply, usage = chat(
            [
                {"role": "system", "content": SYSTEM_CHECK},
                {
                    "role": "user",
                    "content": f"PERGUNTA: {question}\n\n" + "\n\n".join(blocks) + suffix,
                },
            ],
            check_schema(len(draft.statements)),
            1200,
        )
    except json.JSONDecodeError:
        # Cut by the token limit. An answer nobody could check is not worth more than a refusal.
        reply, usage = {"statements": [], "answers_question": False}, {"truncated": 1}
    return Check(
        reply["statements"],
        bool(reply["answers_question"]),
        time.perf_counter() - started,
        usage,
    )


def apply(draft: Answer, check: Check, policy: str) -> Answer:
    """Turn verdicts into the final answer.

    `support` removes statements the passage does not carry; `subject` also removes those about
    another law, person or situation; `question` refuses when the draft does not give what was
    asked. Policies are joined with "+". An answer left without statements is a refusal.
    """
    rules = set(policy.split("+"))
    kept = [
        s
        for s, verdict in zip(draft.statements, check.statements, strict=False)
        if ("support" not in rules or verdict["supported"])
        and ("subject" not in rules or verdict["same_subject"])
    ]
    if "question" in rules and not check.answers_question:
        kept = []
    return replace(draft, answerable=bool(kept), statements=kept)
