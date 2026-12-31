"""Faithfulness check by a second local LLM, together with a test of the judge itself.

The judge is from another model family than the generator, to avoid a model approving its own
habits. It is never trusted blindly: `validate` measures it on pairs whose label is known by
construction, and the report shows that error rate next to its verdicts.

The judge sees what the generator saw: the question, the name of the source and the passage. A
first version saw only the statement and the passage, so it could not judge short answers.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from typing import Any

import httpx
import yaml

from raglgpd.chunking import Chunk, fixed
from raglgpd.config import LLM_URL, RESULTS, ROOT
from raglgpd.dataset import Question, load_questions, load_split
from raglgpd.download import verify_corpus
from raglgpd.evaluate_answers import load_records
from raglgpd.ingest import Document, load
from raglgpd.metrics import bootstrap, coverage

PAIRS = ROOT / "eval" / "judge_pairs.yaml"
KINDS = ("true", "altered", "other")

PROMPT = """Você verifica se uma AFIRMAÇÃO, dada em resposta a uma PERGUNTA, é sustentada por um \
TRECHO de documento.

Responda true somente se tudo o que a afirmação diz pode ser concluído do trecho e do nome da \
fonte. Responda false se algum número, prazo, sujeito, condição ou negação for diferente, se o \
trecho tratar de outro assunto ou de outra norma, ou se a informação não estiver no trecho. A \
pergunta serve só de contexto. Ignore seu conhecimento próprio. Diferenças de redação não \
importam."""

# One bare word. With a JSON schema the model returned an empty reply for some passages, and a
# verdict must never be guessed from a missing one.
GRAMMAR = 'root ::= "true" | "false"'


def judge(question: str, statement: str, label: str, source: str) -> bool:
    """Ask whether the source supports the statement."""
    content = f"TRECHO ({label}):\n{source}\n\nPERGUNTA: {question}\n\nAFIRMAÇÃO: {statement}"
    response = httpx.post(
        f"{LLM_URL}/v1/chat/completions",
        timeout=600,
        json={
            "messages": [
                {"role": "system", "content": PROMPT},
                {"role": "user", "content": content},
            ],
            "temperature": 0,
            "seed": 13,
            "max_tokens": 10,
            "grammar": GRAMMAR,
        },
    )
    response.raise_for_status()
    body = response.json()
    reply = (body["choices"][0]["message"]["content"] or "").strip()
    if reply not in ("true", "false"):
        raise ValueError(f"judge gave no verdict: {body}")
    return bool(reply == "true")


def fingerprint() -> dict[str, str]:
    """Identify the judge. A validation made by another model or prompt says nothing about it."""
    body = httpx.get(f"{LLM_URL}/v1/models", timeout=30).json()
    parts = PROMPT + GRAMMAR + PAIRS.read_text(encoding="utf-8")
    return {
        "model": str(body["data"][0]["id"]).rsplit("/", 1)[-1],
        "prompt_and_pairs": hashlib.sha256(parts.encode()).hexdigest()[:16],
    }


def build_pairs(corpus: dict[str, Document]) -> list[dict[str, Any]]:
    """Return labelled pairs from tuning questions.

    "true": the statement and its passage. "altered": one fact changed, same passage. "other":
    the true statement with the passage of another question, from the same document when there is
    one, because that is the confusion a judge should notice. It must not contain any of the
    evidence of the question.
    """
    tune = set(load_split()["tune"])
    questions = {q.id: q for q in load_questions(corpus)}
    items: list[tuple[dict[str, Any], Question, Chunk]] = []
    for raw in yaml.safe_load(PAIRS.read_text(encoding="utf-8")):
        q = questions[raw["id"]]
        if q.id not in tune:
            raise ValueError(f"{q.id} is a test question")
        span = q.evidence[0][0]
        passage = max(fixed(corpus[span.doc_id], 200), key=lambda c: coverage(span, [c]))
        if coverage(span, [passage]) < 1:
            raise ValueError(f"{q.id}: no passage holds the whole evidence")
        items.append((raw, q, passage))
    pairs = []
    for i, (raw, q, passage) in enumerate(items):
        following = [items[(i + k) % len(items)][2] for k in range(1, len(items))]
        unrelated = [
            c for c in following if not any(coverage(s, [c]) for e in q.evidence for s in e)
        ]
        other = next((c for c in unrelated if c.doc_id == passage.doc_id), unrelated[0])
        rows = [("true", raw["faithful"], passage), ("other", raw["faithful"], other)]
        rows += [("altered", text, passage) for text in raw["altered"]]
        for kind, statement, chunk in rows:
            pairs.append(
                {
                    "id": q.id,
                    "kind": kind,
                    "question": q.question,
                    "statement": statement,
                    "label": f"{corpus[chunk.doc_id].short}, {chunk.label}",
                    "source": chunk.text,
                }
            )
    return pairs


def by_question(rows: Sequence[dict[str, Any]], key: str) -> dict[str, float]:
    """Mean per question, then bootstrap over questions.

    Statements of one answer share question, context and generation, so they are not independent;
    resampling them one by one would give an interval that is too narrow.
    """
    groups: dict[str, list[float]] = {}
    for row in rows:
        groups.setdefault(row["id"], []).append(float(row[key]))
    return bootstrap([sum(v) / len(v) for v in groups.values()])


def validate() -> dict[str, Any]:
    """Measure the judge on the labelled pairs."""
    pairs = build_pairs(load())
    for pair in pairs:
        pair["supported"] = judge(
            pair["question"], pair["statement"], pair["label"], pair.pop("source")
        )
        pair["judge_right"] = pair["supported"] == (pair["kind"] == "true")
    kinds = {k: [p for p in pairs if p["kind"] == k] for k in KINDS}
    return {
        "judge": fingerprint(),
        "accuracy_by_kind": {
            k: {**by_question(rows, "judge_right"), "pairs": len(rows)} for k, rows in kinds.items()
        },
        "pairs": pairs,
    }


def run(split: str, names: list[str], force: bool = False) -> None:
    """Validate the judge if needed, then judge every statement of the saved answers."""
    verify_corpus()
    target = RESULTS / f"judge_{split}.json"
    result: dict[str, Any] = json.loads(target.read_text()) if target.exists() else {}
    if not force and set(names) & set(result):
        raise FileExistsError(f"{target.name} already has these configurations; use --force")
    identity = fingerprint()
    validation = RESULTS / "judge_validation.json"
    saved = json.loads(validation.read_text()) if validation.exists() else {}
    if saved.get("judge") != identity:
        saved = validate()
        validation.write_text(json.dumps(saved, indent=1, ensure_ascii=False) + "\n")
    for kind, value in saved["accuracy_by_kind"].items():
        print(
            f"judge accuracy, {kind}: {value['mean']:.3f} (n={value['n']}, {value['pairs']} pairs)"
        )
    corpus = load()
    questions = {q.id: q.question for q in load_questions(corpus)}
    for name in names:
        verdicts = []
        for record in load_records(split, name):
            for s in record["statements"]:
                source = record["sources"][s["source"] - 1]
                doc = corpus[source["doc"]]
                supported = judge(
                    questions[record["id"]],
                    s["text"],
                    f"{doc.short}, {source['label']}",
                    doc.text[source["start"] : source["end"]],
                )
                verdicts.append({"id": record["id"], "text": s["text"], "supported": supported})
        answers = {v["id"]: True for v in verdicts}
        for v in verdicts:
            answers[v["id"]] = answers[v["id"]] and v["supported"]
        result[name] = {
            "judge": identity,
            "statements": len(verdicts),
            "statements_supported": by_question(verdicts, "supported"),
            "answers_fully_supported": bootstrap([float(v) for v in answers.values()]),
            "verdicts": verdicts,
        }
        print(name, result[name]["statements_supported"])
    target.write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
