"""Generate answers for a split and measure them with deterministic metrics.

Answers are appended one by one to a JSONL file, so an interrupted run resumes.
"""

from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Any

import httpx
import numpy as np

from raglgpd.config import CORPUS_FILE, LLM_URL, RESULTS
from raglgpd.dataset import Question, facts_present, load_questions, load_split
from raglgpd.download import verify_corpus
from raglgpd.evaluate import BUDGET_WORDS, CONFIGS, CachedReranker
from raglgpd.generate import SYSTEM, answer, quote_in_source, schema, unsupported_numbers
from raglgpd.ingest import load
from raglgpd.metrics import bootstrap, coverage, found, recall
from raglgpd.models import Embedder
from raglgpd.retrieve import Retriever, take_budget


def fingerprint(name: str) -> dict[str, str]:
    """Identify everything that shapes an answer."""
    config = next(c for c, _ in CONFIGS if c.name == name)
    prompt = json.dumps([SYSTEM, schema(1), BUDGET_WORDS, repr(config)], ensure_ascii=False)
    body = httpx.get(f"{LLM_URL}/v1/models", timeout=30).json()
    return {
        "model": str(body["data"][0]["id"]).rsplit("/", 1)[-1],
        "prompt": hashlib.sha256(prompt.encode()).hexdigest()[:16],
        "corpus": hashlib.sha256(CORPUS_FILE.read_bytes()).hexdigest()[:16],
    }


def check_resume(target: Path, started: bool, current: dict[str, str]) -> None:
    """Refuse to finish a file with a system different from the one that started it."""
    path = target.with_suffix(".meta.json")
    if not started:
        path.write_text(json.dumps(current, indent=1) + "\n", encoding="utf-8")
        return
    saved = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    if {k: saved.get(k) for k in current} != current:
        raise RuntimeError(f"{target.name} was started with another model, prompt or corpus")


def generate_answers(split: str, name: str) -> Path:
    """Answer every question of the split with one retrieval configuration."""
    target = RESULTS / f"answers_{split}_{name}.jsonl"
    done = (
        {json.loads(line)["id"] for line in target.read_text().splitlines()}
        if target.exists()
        else set()
    )
    if done:
        print(f"{name}: reusing {len(done)} saved answers from {target}")
    corpus = load()
    wanted = set(load_split()[split])
    questions = [q for q in load_questions(corpus) if q.id in wanted and q.id not in done]
    if not questions:
        return target
    check_resume(target, bool(done), fingerprint(name))
    config = next(c for c, _ in CONFIGS if c.name == name)
    embedder = Embedder()
    vectors = embedder.encode_cached([q.question for q in questions])
    retriever = Retriever(corpus, config, embedder, CachedReranker())
    embedder.close()
    with target.open("a", encoding="utf-8") as handle:
        for q, vector in zip(questions, vectors, strict=True):
            sources = take_budget(retriever.search(q.question, vector), BUDGET_WORDS)
            result = answer(q.question, sources, corpus)
            record = {
                "id": q.id,
                "answerable": result.answerable,
                "seconds": round(result.seconds, 3),
                "usage": result.usage,
                "statements": [s.__dict__ for s in result.statements],
                "sources": [
                    {"doc": c.doc_id, "label": c.label, "start": c.start, "end": c.end}
                    for c in sources
                ],
            }
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
            handle.flush()
            print(q.id, "answered" if result.answerable else "refused", flush=True)
    return target


def load_records(split: str, name: str) -> list[dict[str, Any]]:
    """Read the answers saved for one configuration; partial files are not measured."""
    path = RESULTS / f"answers_{split}_{name}.jsonl"
    records = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    if sorted(r["id"] for r in records) != sorted(load_split()[split]):
        raise ValueError(f"{path.name}: expected each question of the {split} split exactly once")
    return records


def summarize(split: str, name: str) -> dict[str, Any]:
    """Compute the metrics of one answers file."""
    from raglgpd.chunking import Chunk

    corpus = load()
    questions: dict[str, Question] = {q.id: q for q in load_questions(corpus)}
    per: dict[str, dict[str, float]] = {}
    latencies = []
    unreadable_count = 0
    for record in load_records(split, name):
        q = questions[record["id"]]
        latencies.append(record["seconds"])
        chunks = [
            Chunk(s["doc"], s["start"], s["end"], corpus[s["doc"]].text[s["start"] : s["end"]], "")
            for s in record["sources"]
        ]
        statements = record["statements"]
        row: dict[str, float] = {}
        # A reply cut by the token limit is a failure, not a decision to refuse.
        unreadable = bool(record["usage"].get("truncated"))
        unreadable_count += unreadable
        if not q.answerable:
            row["correct_refusal"] = float(not record["answerable"] and not unreadable)
        else:
            row["wrong_refusal"] = float(not record["answerable"] and not unreadable)
            row["evidence_in_context"] = recall(q.evidence, chunks)
            text = " ".join(s["text"] for s in statements)
            row["correct"] = float(facts_present(q.facts, text) == 1)
        if q.answerable and record["answerable"]:
            cited = [chunks[s["source"] - 1] for s in statements]
            gold = [
                any(coverage(span, [c]) >= 0.5 for e in q.evidence for span in e) for c in cited
            ]
            row["citation_precision"] = float(np.mean(gold))
            row["citation_recall"] = sum(found(e, cited) for e in q.evidence) / len(q.evidence)
        if record["answerable"]:
            row["quote_literal"] = float(
                # Checked again here, not read from the file, so a fix in the check reaches the
                # saved answers without generating them again.
                np.mean(
                    [quote_in_source(s["quote"], chunks[s["source"] - 1].text) for s in statements]
                )
            )
            row["numbers_supported"] = float(
                all(
                    not unsupported_numbers(
                        s["text"],
                        chunks[s["source"] - 1].text
                        + f" {corpus[chunks[s['source'] - 1].doc_id].short} "
                        + " ".join(
                            u.label
                            for u in corpus[chunks[s["source"] - 1].doc_id].units_in(
                                chunks[s["source"] - 1].start, chunks[s["source"] - 1].end
                            )
                        ),
                    )
                    for s in statements
                )
            )
        per[q.id] = row
    names = sorted({m for row in per.values() for m in row})
    return {
        "metrics": {m: bootstrap([row[m] for row in per.values() if m in row]) for m in names},
        "generation_seconds": {
            "p50": float(np.percentile(latencies, 50)),
            "p95": float(np.percentile(latencies, 95)),
        },
        "unreadable": unreadable_count,
        "per_question": per,
    }


def run(split: str, names: list[str]) -> None:
    """Generate and summarize several configurations."""
    RESULTS.mkdir(exist_ok=True)
    target = RESULTS / f"answers_{split}.json"
    if split == "test" and target.exists():
        raise FileExistsError("the test split was already used; refusing to run it again")
    verify_corpus()
    started = time.perf_counter()
    for name in names:
        generate_answers(split, name)
    rescore(split, names)
    print(f"done in {time.perf_counter() - started:.0f}s")


def rescore(split: str, names: list[str]) -> None:
    """Recompute the metrics of saved answers; nothing is generated.

    Used when a metric or a label is corrected. Configurations not named keep their entry.
    """
    verify_corpus()
    target = RESULTS / f"answers_{split}.json"
    summary = json.loads(target.read_text(encoding="utf-8")) if target.exists() else {}
    for name in names:
        summary[name] = summarize(split, name)
        for metric, value in summary[name]["metrics"].items():
            print(f"{name:28s} {metric:22s} {value['mean']:.3f} (n={value['n']})")
    target.write_text(json.dumps(summary, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
