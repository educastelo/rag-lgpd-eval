"""Load the evaluation set, resolve quotes to offsets, and split it."""

from __future__ import annotations

import csv
import io
import json
import random
import re
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

import yaml

from raglgpd.bm25 import fold
from raglgpd.config import QUESTIONS, ROOT
from raglgpd.ingest import Document
from raglgpd.metrics import Evidence, Span

SPLIT_FILE = ROOT / "eval" / "split.json"
REVIEW_FILE = ROOT / "eval" / "review.csv"
SPLIT_SEED = 2026
TUNE_SHARE = 0.4


@dataclass
class Question:
    """One evaluation item. Unanswerable questions have no evidence."""

    id: str
    type: str
    question: str
    answer: str
    facts: list[str]
    evidence: list[Evidence]

    @property
    def answerable(self) -> bool:
        """Whether the corpus contains the answer."""
        return self.type != "unanswerable"


def locate(quote: str, corpus: dict[str, Document], doc_id: str) -> list[Span]:
    """Find a quote in its document, plus identical wording in the others.

    Whitespace is flexible because PDF line breaks are arbitrary. Everything else is literal,
    except letter case in the other documents (the guides quote the law in small capitals).
    """
    words = [re.escape(w) for w in quote.split()]
    pattern = r"\s+".join(words)
    own = [Span(doc_id, m.start(), m.end()) for m in re.finditer(pattern, corpus[doc_id].text)]
    if not own:
        return []
    others = [
        Span(d.id, m.start(), m.end())
        for d in corpus.values()
        if d.id != doc_id
        for m in re.finditer(pattern, d.text, re.IGNORECASE)
    ]
    return own + others


def load_questions(corpus: dict[str, Document], path: Path | None = None) -> list[Question]:
    """Parse the YAML file; raise if any quote is not literally in the corpus."""
    questions, missing = [], []
    for raw in yaml.safe_load((path or QUESTIONS).read_text(encoding="utf-8"))["questions"]:
        evidence: list[Evidence] = []
        for piece in raw.get("evidence", []):
            spans: Evidence = []
            for alternative in piece:
                hits = locate(alternative["quote"], corpus, alternative["doc"])
                if not hits:
                    missing.append(f"{raw['id']} {alternative['doc']}: {alternative['quote'][:90]}")
                spans.extend(hits)
            evidence.append(spans)
        questions.append(
            Question(
                raw["id"],
                raw["type"],
                raw["question"],
                raw.get("answer", ""),
                raw.get("facts", []),
                evidence,
            )
        )
    if missing:
        raise ValueError("quotes not found in the corpus:\n" + "\n".join(missing))
    return questions


def facts_present(facts: list[str], text: str) -> float:
    """Share of the required facts found in the text."""
    folded = fold(text)
    return sum(bool(re.search(f, folded)) for f in facts) / len(facts) if facts else 0.0


def check(corpus: dict[str, Document], path: Path | None = None) -> None:
    """Validate quotes and regular expressions. Reads only: it never touches the review sheet."""
    questions = load_questions(corpus, path)
    for q in questions:
        if q.answerable and facts_present(q.facts, q.answer) < 1:
            raise ValueError(f"{q.id}: the expected answer does not satisfy its own facts")
    print(f"{(path or QUESTIONS).name}: {len(questions)} questions, all quotes found")


GENERATED = ["id", "conjunto", "tipo", "pergunta", "resposta_esperada", "trechos_de_origem"]
HUMAN = ["pergunta_ok", "resposta_ok", "trecho_ok", "comentario"]
CHANGED = "[gabarito alterado depois desta revisão]"


def read_review(path: Path) -> dict[str, dict[str, str]]:
    """Read a sheet, also after a spreadsheet program changed its encoding or separator."""
    data = path.read_bytes()
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("cp1252")
    header = text.split("\n", 1)[0]
    delimiter = max(";,\t", key=header.count)
    rows = list(csv.DictReader(io.StringIO(text, newline=""), delimiter=delimiter))
    if not rows or set(rows[0]) < {"id", *HUMAN}:
        raise ValueError(f"{path.name}: unexpected columns; nothing was changed")
    return {row["id"]: {k: v or "" for k, v in row.items() if k} for row in rows}


def write_review(corpus: dict[str, Document], refresh: bool = False) -> None:
    """Write the sheet for human review, never losing what a person typed.

    An existing sheet is only updated with `refresh`, which keeps the human columns. When the
    expected answer changed after a review, the old marks stay and the comment says so.
    """
    if REVIEW_FILE.exists() and not refresh:
        raise FileExistsError(f"{REVIEW_FILE.name} exists; use --refresh to update and keep marks")
    old = read_review(REVIEW_FILE) if REVIEW_FILE.exists() else {}
    questions = load_questions(corpus)
    orphans = {i for i, r in old.items() if any(r[c].strip() for c in HUMAN)}
    orphans -= {q.id for q in questions}
    if orphans:
        raise ValueError(f"reviewed questions no longer exist: {sorted(orphans)}")
    raw = {q["id"]: q for q in yaml.safe_load(QUESTIONS.read_text("utf-8"))["questions"]}
    split = load_split()
    temporary = REVIEW_FILE.with_suffix(".tmp")
    with temporary.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle, delimiter=";")
        writer.writerow(GENERATED + HUMAN)
        for q in questions:
            quotes = []
            for piece, spans in zip(raw[q.id].get("evidence", []), q.evidence, strict=True):
                unit = corpus[spans[0].doc_id].units_in(spans[0].start, spans[0].end)[0]
                name = corpus[spans[0].doc_id].short
                quotes.append(f"[{name}, {unit.label}] {' '.join(piece[0]['quote'].split())}")
            answer = q.answer or f"(sem resposta no corpus) {raw[q.id]['why']}"
            part = next(name for name, ids in split.items() if q.id in ids)
            new = [q.id, part, q.type, q.question, answer, " | ".join(quotes)]
            before = old.get(q.id, {})
            human = [before.get(c, "") for c in HUMAN]
            # Line endings are ignored because spreadsheet programs rewrite them.
            same = all(
                before.get(c, "").split() == v.split() for c, v in zip(GENERATED, new, strict=True)
            )
            if any(h.strip() for h in human) and not same and CHANGED not in human[-1]:
                human[-1] = f"{CHANGED} {human[-1]}".strip()
            writer.writerow(new + human)
    temporary.replace(REVIEW_FILE)
    print(f"review sheet: {REVIEW_FILE.name}")


def make_split(questions: list[Question]) -> dict[str, list[str]]:
    """Stratified 40/60 split by type and main document, written once."""
    if SPLIT_FILE.exists():
        raise FileExistsError("the split is frozen; delete eval/split.json only to start over")
    groups: dict[str, list[str]] = defaultdict(list)
    for q in questions:
        source = q.evidence[0][0].doc_id if q.type == "single" else ""
        groups[q.type + ("guide" if source.startswith("guia") else source)].append(q.id)
    rng = random.Random(SPLIT_SEED)
    split: dict[str, list[str]] = {"tune": [], "test": []}
    for _, ids in sorted(groups.items()):
        rng.shuffle(ids)
        cut = round(len(ids) * TUNE_SHARE)
        split["tune"] += ids[:cut]
        split["test"] += ids[cut:]
    split = {name: sorted(ids) for name, ids in split.items()}
    SPLIT_FILE.write_text(json.dumps(split, indent=1) + "\n")
    return split


def load_split() -> dict[str, list[str]]:
    """Read the frozen split."""
    result: dict[str, list[str]] = json.loads(SPLIT_FILE.read_text())
    return result
