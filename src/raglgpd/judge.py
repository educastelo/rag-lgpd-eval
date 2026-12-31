"""Faithfulness check by a second local LLM, together with a test of the judge itself.

The judge is from another model family than the generator, to avoid a model approving its own
habits. It is never trusted blindly: `validate` measures it on pairs whose label is known by
construction, and the report shows that error rate next to its verdicts.
"""

from __future__ import annotations

import json
import re
from typing import Any

import httpx

from raglgpd.chunking import fixed
from raglgpd.config import LLM_URL, RESULTS
from raglgpd.dataset import load_questions, load_split
from raglgpd.evaluate_answers import load_records
from raglgpd.ingest import load
from raglgpd.metrics import bootstrap, coverage

PROMPT = """Você verifica se uma AFIRMAÇÃO é sustentada por um TRECHO de documento.

Responda true somente se tudo o que a afirmação diz pode ser concluído do trecho. \
Responda false se algum número, prazo, sujeito, condição ou negação for diferente, ou se a \
informação não estiver no trecho. Ignore seu conhecimento próprio. Diferenças de redação não \
importam."""

# One bare word. With a JSON schema the model returned an empty reply for some passages, and a
# verdict must never be guessed from a missing one.
GRAMMAR = 'root ::= "true" | "false"'


def judge(statement: str, source: str) -> bool:
    """Ask whether the source supports the statement."""
    response = httpx.post(
        f"{LLM_URL}/v1/chat/completions",
        timeout=600,
        json={
            "messages": [
                {"role": "system", "content": PROMPT},
                {"role": "user", "content": f"TRECHO:\n{source}\n\nAFIRMAÇÃO: {statement}"},
            ],
            "temperature": 0,
            "seed": 13,
            "max_tokens": 10,
            "grammar": GRAMMAR,
        },
    )
    response.raise_for_status()
    body = response.json()
    content = (body["choices"][0]["message"]["content"] or "").strip()
    if content not in ("true", "false"):
        raise ValueError(f"judge gave no verdict: {body}")
    return bool(content == "true")


_SWAPS = [
    (r"\bNão\b", "Sim"),
    (r"\bSim\b", "Não"),
    (r"\bnão (?=\w)", ""),
    (r"\bcontrolador\b", "titular"),
    (r"\bUnião\b", "Ásia"),
]


def corrupt(answer: str) -> str | None:
    """Make a true answer false: change a number if there is one, else flip a key word."""
    match = re.search(r"\d+", answer)
    if match:
        return answer[: match.start()] + str(int(match.group()) * 3 + 1) + answer[match.end() :]
    for pattern, replacement in _SWAPS:
        changed = re.sub(pattern, replacement, answer, count=1)
        if changed != answer:
            return changed
    return None


def validate() -> dict[str, Any]:
    """Measure the judge on tuning questions with a single piece of evidence.

    Positive pair: expected answer + the passage that holds the evidence. Negative pairs: the
    same answer with one fact changed, and the same answer against another question's passage.
    """
    corpus = load()
    tune = set(load_split()["tune"])
    items = []
    for q in load_questions(corpus):
        if q.id in tune and q.answerable and len(q.evidence) == 1:
            span = q.evidence[0][0]
            best = max(fixed(corpus[span.doc_id], 200), key=lambda c: coverage(span, [c]))
            items.append((q, best.text))
    pairs: list[dict[str, Any]] = []
    for i, (q, source) in enumerate(items):
        pairs.append({"id": q.id, "kind": "true", "statement": q.answer, "source": source})
        changed = corrupt(q.answer)
        if changed:
            pairs.append({"id": q.id, "kind": "altered", "statement": changed, "source": source})
        other = items[(i + 1) % len(items)][1]
        pairs.append({"id": q.id, "kind": "other", "statement": q.answer, "source": other})
    for pair in pairs:
        pair["supported"] = judge(pair["statement"], pair.pop("source"))
        pair["judge_right"] = pair["supported"] == (pair["kind"] == "true")
    kinds = ("true", "altered", "other")
    return {
        "accuracy_by_kind": {
            k: bootstrap([float(p["judge_right"]) for p in pairs if p["kind"] == k]) for k in kinds
        },
        "pairs": pairs,
    }


def run(split: str, names: list[str]) -> None:
    """Validate the judge if needed, then judge every statement of the saved answers."""
    validation = RESULTS / "judge_validation.json"
    if not validation.exists():
        validation.write_text(json.dumps(validate(), indent=1, ensure_ascii=False) + "\n")
    for kind, value in json.loads(validation.read_text())["accuracy_by_kind"].items():
        print(f"judge accuracy, {kind}: {value['mean']:.3f} (n={value['n']})")
    corpus = load()
    result: dict[str, Any] = {}
    for name in names:
        verdicts = []
        for record in load_records(split, name):
            for s in record["statements"]:
                source = record["sources"][s["source"] - 1]
                text = corpus[source["doc"]].text[source["start"] : source["end"]]
                verdicts.append(
                    {"id": record["id"], "text": s["text"], "supported": judge(s["text"], text)}
                )
        by_answer: dict[str, list[bool]] = {}
        for v in verdicts:
            by_answer.setdefault(v["id"], []).append(v["supported"])
        result[name] = {
            "statements_supported": bootstrap([float(v["supported"]) for v in verdicts]),
            "answers_fully_supported": bootstrap([float(all(v)) for v in by_answer.values()]),
            "verdicts": verdicts,
        }
        print(name, result[name]["statements_supported"])
    (RESULTS / f"judge_{split}.json").write_text(
        json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8"
    )
