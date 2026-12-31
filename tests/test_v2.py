"""Version 2: routing, second look, corpus without empty pages, and the runner."""

import json

import numpy as np
import pytest

from raglgpd import check, runner, systems
from raglgpd.check import Check, apply, examine
from raglgpd.chunking import chunk_corpus
from raglgpd.generate import Answer, Statement
from raglgpd.ingest import without_pages
from raglgpd.retrieve import RetrievalConfig, Retriever
from raglgpd.routing import BRAZIL, EUROPE, sides
from raglgpd.systems import BASELINE, SYSTEMS, V1, V2, System


class FakeEmbedder:
    def encode(self, texts):
        rows = [[1.0 + ("multa" in t.lower()), 1.0, "cookies" in t.lower()] for t in texts]
        return np.asarray(rows, dtype=np.float32)

    encode_cached = encode

    def close(self):
        pass


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("Compare a multa da LGPD com a do AI Act.", [BRAZIL, EUROPE]),
        ("O que muda entre a lei brasileira e o regulamento europeu?", [BRAZIL, EUROPE]),
        ("A ANPD exige registro?", [BRAZIL]),
        ("Isso vale na União Europeia?", [EUROPE]),
        ("O que é um cookie?", []),
        ("Quem duelou no Brasileirão?", []),
    ],
)
def test_sides_named_by_a_question(question, expected):
    assert sides(question) == expected


def test_published_systems_are_unchanged():
    # Changing either would make the comparison with version 1 meaningless.
    assert (BASELINE.fingerprint(), V1.fingerprint()) == ("8cab51a994d06a7d", "842a1889bf02ead1")
    assert BASELINE.corpus == V1.corpus == "v1"


def test_skipped_page_cannot_be_retrieved_and_offsets_stay(corpus):
    guide = corpus["guide"]
    guide.add_unit("p. 4", "", ["Diretor: Fulano de Tal."])
    shorter = without_pages(guide, [4])
    assert shorter.text == guide.text
    assert all("Fulano" not in c.text for c in chunk_corpus({"g": shorter}, "structural", 50))
    with pytest.raises(ValueError, match="not indexed"):
        without_pages(guide, [9])


def test_comparison_gets_passages_from_both_sides(corpus, monkeypatch):
    monkeypatch.setattr(systems, "sides", lambda _: [("law",), ("guide",)])
    config = RetrievalConfig("x", strategy="structural")
    retriever = Retriever(corpus, config, FakeEmbedder())
    # Room for one passage only: without the split the second document is left out.
    together = System("a", config, budget=10).retrieve(retriever, "multa")
    apart = System("b", config, budget=10, routing="split").retrieve(retriever, "multa")
    assert {c.doc_id for c in together} == {"law"}
    assert {c.doc_id for c in apart} == {"law", "guide"}


def draft(corpus):
    chunks = chunk_corpus(corpus, "structural", 100)
    return Answer(True, [Statement("A", 1, "q"), Statement("B", 2, "q")], chunks)


def verdict(same, supported):
    return {"passage_about": "", "same_subject": same, "supported": supported}


@pytest.mark.parametrize(
    ("policy", "answers", "kept"),
    [
        ("support", False, ["A", "B"]),
        ("support+subject", False, ["A"]),
        ("support+subject+question", False, []),
        ("support+subject+question", True, ["A"]),
    ],
)
def test_check_only_removes(corpus, policy, answers, kept):
    result = apply(
        draft(corpus), Check([verdict(True, True), verdict(False, True)], answers), policy
    )
    assert [s.text for s in result.statements] == kept
    assert result.answerable == bool(kept)


def test_check_cut_by_the_limit_becomes_a_refusal(corpus, monkeypatch):
    def cut(*_):
        raise json.JSONDecodeError("cut", "", 0)

    monkeypatch.setattr(check, "chat", cut)
    result = examine("P?", draft(corpus), corpus)
    assert result.usage == {"truncated": 1}
    assert not apply(draft(corpus), result, "support").answerable


@pytest.fixture
def world(tmp_path, monkeypatch, corpus):
    """Questions file outside the repository, one system and no model."""
    questions = tmp_path / "other.yaml"
    questions.write_text(
        "questions:\n- {id: a, question: 'Multa?'}\n- {id: b, question: 'Cookies?'}\n"
    )
    system = System("tiny", RetrievalConfig("x", strategy="structural"))
    monkeypatch.setitem(SYSTEMS, "tiny", system)
    monkeypatch.setattr(runner, "load", lambda _: corpus)
    monkeypatch.setattr(runner, "verify_corpus", lambda _: None)
    monkeypatch.setattr(runner, "Embedder", FakeEmbedder)
    monkeypatch.setattr(runner, "identity", lambda *_: {"system": system.fingerprint()})
    asked = []

    def respond(self, question, sources, corpus):
        asked.append(question)
        reply = Answer(True, [Statement("Sim", 1, "q")], list(sources))
        return reply, reply, None

    monkeypatch.setattr(System, "respond", respond)
    return questions, tmp_path / "out", asked


def test_runner_resumes_after_an_interruption(world):
    questions, out, asked = world
    target = runner.run(questions, "tiny", out)
    first, second = target.read_text().splitlines()
    target.write_text(f"{first}\n{second[:30]}")  # killed while writing the second answer
    runner.run(questions, "tiny", out)
    assert asked == ["Multa?", "Cookies?", "Cookies?"]
    assert [r["id"] for r in runner.read_answers(target)] == ["a", "b"]
    runner.run(questions, "tiny", out)
    assert len(asked) == 3


def test_runner_refuses_to_mix_systems(world, monkeypatch):
    questions, out, _ = world
    target = runner.run(questions, "tiny", out)
    target.write_text(target.read_text().splitlines()[0] + "\n")
    monkeypatch.setattr(runner, "identity", lambda *_: {"system": "another"})
    with pytest.raises(RuntimeError, match="another model"):
        runner.run(questions, "tiny", out)


def test_repeated_question_ids_are_refused(tmp_path):
    path = tmp_path / "q.yaml"
    path.write_text("questions:\n- {id: a, question: X}\n- {id: a, question: Y}\n")
    with pytest.raises(ValueError, match="repeated"):
        runner.read_questions(path)


def test_version_2_is_frozen():
    # The new test runs once. A change here after that run means the published numbers are stale.
    assert V2.fingerprint() == "591a187bf4a5557c"
    assert (V2.corpus, V2.routing, V2.retrieval.rerank) == ("v2", "split", True)
