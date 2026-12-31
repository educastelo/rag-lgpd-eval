import json

import pytest

from raglgpd import evaluate_answers, lock
from raglgpd.dataset import Question
from raglgpd.evaluate_answers import check_resume, load_records, summarize


@pytest.fixture
def results(tmp_path, monkeypatch, corpus):
    questions = [Question("a", "unanswerable", "A?", "", [], [])]
    questions += [Question("b", "unanswerable", "B?", "", [], [])]
    monkeypatch.setattr(evaluate_answers, "RESULTS", tmp_path)
    monkeypatch.setattr(evaluate_answers, "load", lambda: corpus)
    monkeypatch.setattr(evaluate_answers, "load_questions", lambda _: questions)
    monkeypatch.setattr(evaluate_answers, "load_split", lambda: {"tune": ["a", "b"]})
    return tmp_path


def save(folder, records):
    lines = [
        json.dumps({"id": i, "answerable": False, "seconds": 1, "usage": u, "statements": []})
        for i, u in records
    ]
    text = "\n".join(line[:-1] + ', "sources": []}' for line in lines)
    (folder / "answers_tune_x.jsonl").write_text(text)


def test_cut_reply_is_not_a_correct_refusal(results):
    save(results, [("a", {}), ("b", {"truncated": 1})])
    summary = summarize("tune", "x")
    assert summary["metrics"]["correct_refusal"]["mean"] == 0.5
    assert summary["unreadable"] == 1


@pytest.mark.parametrize("ids", [["a"], ["a", "b", "b"], ["a", "c"]])
def test_partial_or_repeated_answers_are_not_measured(results, ids):
    save(results, [(i, {}) for i in ids])
    with pytest.raises(ValueError, match="exactly once"):
        load_records("tune", "x")


def test_resume_needs_the_same_system(tmp_path):
    target = tmp_path / "answers.jsonl"
    system = {"model": "m", "prompt": "p", "corpus": "c"}
    check_resume(target, False, system)
    check_resume(target, True, system)
    with pytest.raises(RuntimeError, match="another model"):
        check_resume(target, True, {**system, "prompt": "changed"})


def test_second_evaluation_is_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(lock, "CACHE_DIR", tmp_path)
    with (
        lock.exclusive(),
        pytest.raises(RuntimeError, match="another evaluation"),
        lock.exclusive(),
    ):
        pass
    with lock.exclusive():
        pass
