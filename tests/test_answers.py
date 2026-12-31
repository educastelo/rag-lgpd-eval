import json

import httpx
import pytest

from raglgpd import generate
from raglgpd.chunking import chunk_corpus
from raglgpd.dataset import facts_present, locate
from raglgpd.evaluate_answers import unsupported_numbers
from raglgpd.generate import REFUSAL, answer, quote_in_source, schema
from raglgpd.judge import corrupt


def fake_llm(monkeypatch, content: str) -> None:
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
    ['{"answerable": false, "statements": []}', '{"answerable": true, "statements": []}', '{"ans'],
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


def test_corrupt_changes_the_meaning():
    assert corrupt("Em até 15 dias.") == "Em até 46 dias."
    assert corrupt("Não, é proibido.") == "Sim, é proibido."
