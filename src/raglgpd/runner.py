"""Answer a file of questions with one complete system, and measure the saved answers.

The questions file can be outside the repository, so a test can be written, kept and run by
someone who does not build the system. Answering reads only `id` and `question`: labels are opened
by `score`, in another command.
"""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Any

import httpx
import numpy as np
import yaml

from raglgpd.config import CORPUS_FILES, LLM_URL
from raglgpd.dataset import load_questions
from raglgpd.download import verify_corpus
from raglgpd.evaluate import CachedReranker
from raglgpd.evaluate_answers import check_resume, score_record
from raglgpd.ingest import load
from raglgpd.metrics import bootstrap
from raglgpd.models import Embedder, Reranker
from raglgpd.retrieve import Retriever
from raglgpd.systems import SYSTEMS, System


def target_file(questions: Path, system: str, out: Path) -> Path:
    """Where the answers of one system to one questions file are kept."""
    return out / f"{questions.stem}_{system}.jsonl"


def read_questions(path: Path) -> list[tuple[str, str]]:
    """Return identifiers and texts only, so that no label can reach the system."""
    items = yaml.safe_load(path.read_text(encoding="utf-8"))["questions"]
    pairs = [(str(q["id"]), str(q["question"])) for q in items]
    if len({i for i, _ in pairs}) != len(pairs):
        raise ValueError(f"{path.name}: repeated question id")
    return pairs


def read_answers(path: Path) -> list[dict[str, Any]]:
    """Read saved answers, dropping a last line cut by an interruption."""
    if not path.exists():
        return []
    text = path.read_text(encoding="utf-8")
    whole, _, rest = text.rpartition("\n")
    if rest:
        print(f"{path.name}: dropping an incomplete last line")
        path.write_text(whole + "\n" if whole else "", encoding="utf-8")
    return [json.loads(line) for line in whole.splitlines()]


def identity(system: System, questions: Path) -> dict[str, str]:
    """Everything that must not change between the first answer of a file and the last."""
    body = httpx.get(f"{LLM_URL}/v1/models", timeout=30).json()
    served = str(body["data"][0]["id"]).rsplit("/", 1)[-1]
    if served != system.model:
        raise RuntimeError(f"{system.name} needs {system.model}, but the server has {served}")
    return {
        "system": system.fingerprint(),
        "model": served,
        "corpus": hashlib.sha256(CORPUS_FILES[system.corpus].read_bytes()).hexdigest(),
        "questions": hashlib.sha256(questions.read_bytes()).hexdigest(),
    }


def run(questions: Path, name: str, out: Path, cache: bool = False) -> Path:
    """Answer what is still missing, appending one line per question."""
    system = SYSTEMS[name]
    out.mkdir(parents=True, exist_ok=True)
    target = target_file(questions, name, out)
    done = {r["id"] for r in read_answers(target)}
    todo = [(i, text) for i, text in read_questions(questions) if i not in done]
    print(f"{name}: {len(done)} saved, {len(todo)} to answer", flush=True)
    if not todo:
        return target
    verify_corpus(system.corpus)
    check_resume(target, bool(done), identity(system, questions))
    corpus = load(system.corpus)
    embedder = Embedder()
    # All questions are encoded first so that the two retrieval models never share memory.
    embedder.encode(["aquecimento"])
    vectors, encoding = [], []
    for _, text in todo:
        started = time.perf_counter()
        vectors.append(embedder.encode([text])[0])
        encoding.append(time.perf_counter() - started)
    reranker: Reranker | None = None
    if system.retrieval.rerank:
        reranker = CachedReranker() if cache else Reranker()
        reranker.score("aquecimento", ["O primeiro uso carrega o modelo e não entra no tempo."])
    retriever = Retriever(corpus, system.retrieval, embedder, reranker)
    embedder.close()
    with target.open("a", encoding="utf-8") as handle:
        for (identifier, text), vector, seconds in zip(todo, vectors, encoding, strict=True):
            started = time.perf_counter()
            sources = system.retrieve(retriever, text, vector)
            searching = time.perf_counter() - started + seconds
            final, draft, verdicts = system.respond(text, sources, corpus)
            checking = verdicts.seconds if verdicts else 0.0
            usage = dict(final.usage)
            if verdicts and verdicts.usage.get("truncated"):
                usage["check_truncated"] = 1
            record = {
                "id": identifier,
                "question": text,
                "answerable": final.answerable,
                "text": final.text,
                "statements": [s.__dict__ for s in final.statements],
                "sources": [
                    {"doc": c.doc_id, "label": c.label, "start": c.start, "end": c.end}
                    for c in sources
                ],
                "draft": [s.__dict__ for s in draft.statements] if verdicts else None,
                "check": (
                    {"statements": verdicts.statements, "answers": verdicts.answers_question}
                    if verdicts
                    else None
                ),
                "usage": usage,
                "seconds": {
                    "retrieval": round(searching, 3),
                    "generation": round(draft.seconds, 3),
                    "check": round(checking, 3),
                    "total": round(searching + draft.seconds + checking, 3),
                },
            }
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
            handle.flush()
            print(identifier, "answered" if final.answerable else "refused", flush=True)
    return target


def handled(row: dict[str, float]) -> float:
    """Automatic version of the protocol's verdict: all the facts, or a refusal when due."""
    return row["correct"] if "correct" in row else row["correct_refusal"]


def score(questions: Path, names: list[str], out: Path) -> None:
    """Measure saved answers and compare each system with its reference, question by question."""
    rows: dict[str, dict[str, dict[str, float]]] = {}
    summary: dict[str, Any] = {}
    for name in names:
        system = SYSTEMS[name]
        verify_corpus(system.corpus)
        corpus = load(system.corpus)
        labelled = {q.id: q for q in load_questions(corpus, questions)}
        records = read_answers(target_file(questions, name, out))
        if sorted(r["id"] for r in records) != sorted(labelled):
            raise ValueError(f"{name}: expected each question of {questions.name} exactly once")
        per = {r["id"]: score_record(labelled[r["id"]], r, corpus) for r in records}
        for row in per.values():
            row["handled"] = handled(row)
        rows[name] = per
        metrics = sorted({m for row in per.values() for m in row})
        summary[name] = {
            "compared_with": system.compared_with,
            "metrics": {m: bootstrap([r[m] for r in per.values() if m in r]) for m in metrics},
            "seconds": {
                part: {
                    f"p{p}": float(np.percentile([r["seconds"][part] for r in records], p))
                    for p in (50, 95)
                }
                for part in records[0]["seconds"]
            },
            "unreadable": sum(bool(r["usage"].get("truncated")) for r in records),
            "per_question": per,
        }
        if system.compared_with in rows:
            base = rows[system.compared_with]
            shared = ("handled", "correct", "correct_refusal", "evidence_in_context")
            summary[name]["difference"] = {
                m: bootstrap([per[i][m] - base[i][m] for i in per if m in per[i]]) for m in shared
            }
        cells = "  ".join(
            f"{m}={summary[name]['metrics'][m]['mean']:.3f}"
            for m in ("handled", "correct", "wrong_refusal", "correct_refusal")
        )
        print(f"{name:24s} {cells}  p50={summary[name]['seconds']['total']['p50']:.1f}s")
    path = out / f"{questions.stem}_scores.json"
    path.write_text(json.dumps(summary, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
