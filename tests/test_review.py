import csv

import pytest

from raglgpd import dataset
from raglgpd.dataset import CHANGED, HUMAN, read_review, write_review

YAML = """questions:
- id: q1
  type: unanswerable
  question: Pergunta?
  why: {why}
"""


@pytest.fixture
def sheet(tmp_path, monkeypatch, corpus):
    (tmp_path / "questions.yaml").write_text(YAML.format(why="motivo"))
    monkeypatch.setattr(dataset, "QUESTIONS", tmp_path / "questions.yaml")
    monkeypatch.setattr(dataset, "REVIEW_FILE", tmp_path / "review.csv")
    monkeypatch.setattr(dataset, "load_split", lambda: {"tune": ["q1"], "test": []})
    write_review(corpus)
    return tmp_path / "review.csv"


def fill(path, delimiter=";", encoding="utf-8-sig"):
    rows = read_review(path)
    rows["q1"].update(pergunta_ok="sim", comentario="revisão; com vírgula, acento")
    with path.open("w", encoding=encoding, newline="") as handle:
        writer = csv.DictWriter(handle, rows["q1"], delimiter=delimiter)
        writer.writeheader()
        writer.writerows(rows.values())


def test_existing_sheet_is_never_overwritten(sheet, corpus):
    fill(sheet)
    before = sheet.read_bytes()
    with pytest.raises(FileExistsError):
        write_review(corpus)
    dataset.check(corpus)
    assert sheet.read_bytes() == before


@pytest.mark.parametrize(("delimiter", "encoding"), [(";", "utf-8-sig"), (",", "cp1252")])
def test_refresh_keeps_human_columns(sheet, corpus, delimiter, encoding):
    fill(sheet, delimiter, encoding)
    write_review(corpus, refresh=True)
    row = read_review(sheet)["q1"]
    assert [row[c] for c in HUMAN] == ["sim", "", "", "revisão; com vírgula, acento"]


def test_refresh_flags_labels_changed_after_the_review(sheet, corpus):
    fill(sheet)
    (sheet.parent / "questions.yaml").write_text(YAML.format(why="outro motivo"))
    write_review(corpus, refresh=True)
    assert read_review(sheet)["q1"]["comentario"].startswith(CHANGED)


def test_reviewed_question_cannot_disappear(sheet, corpus):
    fill(sheet)
    (sheet.parent / "questions.yaml").write_text(YAML.format(why="x").replace("q1", "q2"))
    with pytest.raises(ValueError, match="q1"):
        write_review(corpus, refresh=True)
