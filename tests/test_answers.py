import json

import httpx
import pytest

from raglgpd import generate
from raglgpd.chunking import chunk_corpus
from raglgpd.dataset import facts_present, locate
from raglgpd.generate import (
    REFUSAL,
    UNREADABLE,
    answer,
    quote_in_source,
    schema,
    unsupported_numbers,
    weak_support,
)
from raglgpd.judge import by_question


def fake_llm(monkeypatch, content: str | None) -> None:
    def post(url, **kwargs):
        body = {"choices": [{"message": {"content": content}}], "usage": {}}
        return httpx.Response(200, json=body, request=httpx.Request("POST", url))

    monkeypatch.setattr(generate.httpx, "post", post)


def test_quote_check():
    source = "A multa é de até 2% do faturamento, limitada a R$ 50 milhões."
    assert quote_in_source("a MULTA e de ate 2%", source)
    assert quote_in_source("A multa ... limitada a R$ 50", source)
    assert not quote_in_source("multa de 3%", source)
    assert not quote_in_source("", source)


def test_schema_only_allows_given_sources():
    item = schema(3)["properties"]["statements"]["items"]
    assert item["properties"]["source"]["enum"] == [1, 2, 3]


def test_cited_answer(monkeypatch, corpus):
    statement = {"text": "A multa vai até 2%.", "source": 2, "quote": "até 2% do faturamento"}
    fake_llm(monkeypatch, json.dumps({"answerable": True, "statements": [statement]}))
    result = answer("Qual a multa?", chunk_corpus(corpus, "structural", 100), corpus)
    assert result.text == "A multa vai até 2%. [2]"
    assert result.statements[0].quote_ok
    assert result.cited[0].label == "art. 2º"


@pytest.mark.parametrize(
    "content",
    ['{"answerable": false, "statements": []}', '{"answerable": true, "statements": []}'],
)
def test_refusals(monkeypatch, corpus, content):
    fake_llm(monkeypatch, content)
    result = answer("Pergunta", chunk_corpus(corpus, "structural", 100), corpus)
    assert result.text == REFUSAL


def test_unsupported_numbers():
    source = "limitada a R$ 50.000.000,00 por infração; 35 000 000 EUR; 7 %"
    assert unsupported_numbers("até R$ 50 milhões, 35 milhões de euros ou 7%", source) == []
    assert unsupported_numbers("até 9%", source) == ["9"]


def test_facts_ignore_accents():
    assert facts_present(["revisao", r"\bnao\b"], "Não há revisão") == 1
    assert facts_present(["revisao", "multa"], "revisão") == 0.5


def test_locate_is_literal_but_whitespace_tolerant(corpus):
    span = locate("dados pessoais. I - item", corpus, "law")[0]
    assert corpus["law"].text[span.start : span.end] == "dados pessoais.\nI - item"
    assert locate("dados sensíveis", corpus, "law") == []


def test_judge_interval_counts_questions_not_statements():
    rows = [{"id": "a", "ok": 1}, {"id": "a", "ok": 1}, {"id": "a", "ok": 1}, {"id": "b", "ok": 0}]
    result = by_question(rows, "ok")
    assert result["n"] == 2 and result["mean"] == 0.5


@pytest.mark.parametrize(
    ("quote", "source", "expected"),
    [
        ("serão considerados dados pessoais", "não serão considerados dados pessoais", False),
        ("não serão considerados dados pessoais", "não serão considerados dados pessoais", True),
        ("dados", "dados pessoais", False),
        ("nos termos do artigo 5º", "nos termos do artigo 5.º, n.º 1", True),
        ("não ... pode tratar dados", "pode tratar dados, caso não haja lei", False),
    ],
)
def test_quote_check_rejects_misleading_cuts(quote, source, expected):
    assert quote_in_source(quote, source) is expected


def test_numbers_need_their_scale():
    assert unsupported_numbers("em 50 dias", "R$ 50.000.000,00") == ["50"]
    assert unsupported_numbers("50.000.000", "50 milhões") == []
    assert unsupported_numbers("2,5%", "2,50%") == []


def test_weak_support_notices_another_subject_only():
    veto = "LGPD, art. 59 Art. 59. (VETADO)."
    assert weak_support("A LGPD foi revogada em 2025", veto)
    rule = "O operador responde solidariamente pelos danos causados pelo tratamento"
    assert not weak_support("O operador responde solidariamente pelos danos", rule)


def test_null_content_is_not_reported_as_a_refusal(monkeypatch, corpus):
    fake_llm(monkeypatch, None)
    result = answer("Pergunta", chunk_corpus(corpus, "structural", 100), corpus)
    assert not result.answerable and result.text == UNREADABLE


@pytest.mark.parametrize(("text", "expected"), [("até 2%", 1), ("até 12%", 0)])
def test_number_patterns_need_a_boundary(text, expected):
    assert facts_present([r"\b2 ?%"], text) == expected
