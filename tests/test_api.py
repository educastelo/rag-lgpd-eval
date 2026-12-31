import json

import pytest
from fastapi.testclient import TestClient
from test_answers import fake_llm
from test_retrieval import FakeEmbedder

from raglgpd import api


@pytest.fixture
def client(monkeypatch, corpus, tmp_path):
    present = tmp_path / "corpus.json"
    present.write_text("{}")
    monkeypatch.setattr(api, "CORPUS_FILE", present)
    monkeypatch.setattr(api, "load", lambda: corpus)
    monkeypatch.setattr(api, "Embedder", FakeEmbedder)
    monkeypatch.setattr(api, "RETRIEVAL", "structural+header")
    with TestClient(api.app) as test_client:
        yield test_client


def test_answer_has_sources_and_disclaimer(client, monkeypatch):
    statement = {"text": "Até 2%.", "source": 1, "quote": "2%"}
    fake_llm(monkeypatch, json.dumps({"answerable": True, "statements": [statement]}))
    body = client.post("/ask", json={"question": "Qual a multa anual?"}).json()
    assert body["answer"] == "Até 2%. [1]"
    assert body["sources"][0]["cited"] and body["sources"][0]["url"].startswith("https://")
    assert "aconselhamento" in body["disclaimer"]


def test_llm_down_is_503(client):
    assert client.post("/ask", json={"question": "Qual a multa?"}).status_code == 503


def test_validation_health_and_page(client):
    assert client.post("/ask", json={"question": "a"}).status_code == 422
    assert client.get("/health").json()["status"] == "ok"
    assert "aconselhamento" in client.get("/").text
