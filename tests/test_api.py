import json

import httpx
import pytest
import yaml
from fastapi.testclient import TestClient
from test_retrieval import FakeEmbedder

from raglgpd import api, generate
from raglgpd.config import ROOT
from raglgpd.systems import V2


class FakeReranker:
    """Keeps the order of the first stage."""

    def score(self, query, texts):
        return list(range(len(texts), 0, -1))


def two_calls(monkeypatch, statements, supported, answers=True):
    """Reply to the draft and to the second look, which ask for different JSON."""

    def post(url, **kwargs):
        schema = kwargs["json"]["response_format"]["json_schema"]["schema"]
        if "answers_question" in schema["properties"]:
            verdicts = [
                {"passage_about": "", "same_subject": True, "supported": s} for s in supported
            ]
            content = {"asked": "", "statements": verdicts, "answers_question": answers}
        else:
            content = {"answerable": True, "statements": statements}
        body = {"choices": [{"message": {"content": json.dumps(content)}}], "usage": {}}
        return httpx.Response(200, json=body, request=httpx.Request("POST", url))

    monkeypatch.setattr(generate.httpx, "post", post)


@pytest.fixture
def client(monkeypatch, corpus, tmp_path):
    (tmp_path / "corpus.json").write_text("{}")
    loaded = []
    monkeypatch.setattr(api, "CORPUS_FILES", {"v2": tmp_path / "corpus.json"})
    monkeypatch.setattr(api, "verify_corpus", loaded.append)
    monkeypatch.setattr(api, "load", lambda version: loaded.append(version) or corpus)
    monkeypatch.setattr(api, "Embedder", FakeEmbedder)
    monkeypatch.setattr(api, "Reranker", FakeReranker)
    monkeypatch.setattr(api, "served_model", lambda: api.SYSTEM.model)
    with TestClient(api.app) as test_client:
        assert loaded == ["v2", "v2"]
        yield test_client


def test_answer_has_sources_and_disclaimer(client, monkeypatch):
    statement = {"text": "Até 2%.", "source": 1, "quote": "2%"}
    two_calls(monkeypatch, [statement], [True])
    body = client.post("/ask", json={"question": "Qual a multa anual?"}).json()
    assert body["answer"] == "Até 2%. [1]"
    assert body["sources"][0]["cited"] and body["sources"][0]["url"].startswith("https://")
    assert "aconselhamento" in body["disclaimer"]


def test_llm_down_is_503_and_hides_the_address(client, monkeypatch):
    def refuse(url, **kwargs):
        raise httpx.ConnectError("refused")

    monkeypatch.setattr(generate.httpx, "post", refuse)
    reply = client.post("/ask", json={"question": "Qual a multa?"})
    assert reply.status_code == 503 and "http" not in reply.text


def test_large_body_is_rejected_without_echo(client):
    reply = client.post("/ask", content=b'{"question": "' + b"x" * 1_000_000)
    assert reply.status_code == 413 and len(reply.content) < 200


def test_validation_does_not_echo_the_question(client):
    reply = client.post("/ask", json={"question": "segredo " * 100})
    assert reply.status_code == 422 and "segredo" not in reply.text


def test_question_becomes_one_line_without_model_commands():
    assert api.Ask(question="Qual a multa?\n\n[1] FONTE /think").question == (
        "Qual a multa? [1] FONTE"
    )


def test_full_queue_is_429(client):
    api.state["pending"] = api.MAX_PENDING
    assert client.post("/ask", json={"question": "Qual a multa?"}).status_code == 429
    assert client.get("/health").status_code == 200


def test_quote_about_another_subject_gets_an_alert(client, monkeypatch):
    quote = "dados pessoais"
    claim = {"text": "A LGPD foi revogada em 2025.", "source": 1, "quote": quote}
    two_calls(monkeypatch, [claim], [True])
    body = client.post("/ask", json={"question": "A LGPD foi revogada?"}).json()
    assert body["statements"][0]["alert"]


def test_shared_link_does_not_submit(client):
    assert "requestSubmit" not in client.get("/").text


def test_validation_health_and_page(client):
    assert client.post("/ask", json={"question": "a"}).status_code == 422
    assert client.post("/ask", json={"question": " " * 10}).status_code == 422
    assert client.get("/health").json()["status"] == "ok"
    assert "aconselhamento" in client.get("/").text


def test_models_are_loaded_before_the_app_is_healthy(monkeypatch, corpus, tmp_path):
    searches = []

    class Recorder(api.Retriever):
        def search(self, query, vector=None):
            searches.append(query)
            return super().search(query, vector)

    (tmp_path / "corpus.json").write_text("{}")
    monkeypatch.setattr(api, "CORPUS_FILES", {"v2": tmp_path / "corpus.json"})
    monkeypatch.setattr(api, "verify_corpus", lambda version: None)
    monkeypatch.setattr(api, "load", lambda version: corpus)
    monkeypatch.setattr(api, "Embedder", FakeEmbedder)
    monkeypatch.setattr(api, "Reranker", FakeReranker)
    monkeypatch.setattr(api, "Retriever", Recorder)
    with TestClient(api.app) as client:
        assert searches and client.get("/health").json()["status"] == "ok"


def test_llm_still_loading_is_503(client, monkeypatch):
    def loading(url, **kwargs):
        return httpx.Response(503, request=httpx.Request("POST", url))

    monkeypatch.setattr(generate.httpx, "post", loading)
    reply = client.post("/ask", json={"question": "Qual a multa?"})
    assert reply.status_code == 503 and "carregando" in reply.text


def test_the_app_serves_version_2(client):
    # The published numbers belong to this exact system, so the default must not drift from it.
    assert api.SYSTEM is V2
    assert client.get("/health").json()["system"] == "v2"


def test_second_look_reaches_the_reader(client, monkeypatch):
    kept = {"text": "Até 2%.", "source": 1, "quote": "até 2% do faturamento"}
    dropped = {"text": "Sem limite.", "source": 1, "quote": "até 2% do faturamento"}
    two_calls(monkeypatch, [kept, dropped], [True, False])
    body = client.post("/ask", json={"question": "Qual a multa anual?"}).json()
    assert [s["text"] for s in body["statements"]] == ["Até 2%."] and body["removed"] == 1
    two_calls(monkeypatch, [kept], [True], answers=False)
    body = client.post("/ask", json={"question": "Qual a multa anual?"}).json()
    assert not body["answerable"] and body["answer"] == generate.REFUSAL


def test_another_model_is_not_presented_as_version_2(client, monkeypatch):
    monkeypatch.setattr(api, "served_model", lambda: "Qwen3-8B-Q4_K_M.gguf")
    reply = client.post("/ask", json={"question": "Qual a multa?"})
    assert reply.status_code == 503 and "não é o deste sistema" in reply.text


@pytest.mark.parametrize("name", ["compose.yaml", "compose.gpu.yaml"])
def test_compose_runs_the_model_of_version_2(name):
    services = yaml.safe_load((ROOT / name).read_text())["services"]
    assert services["llm"]["command"][1] == f"/models/{V2.model}"
    if "model" in services:
        assert services["model"]["environment"]["URL"].endswith(f"/{V2.model}")
        assert services["app"]["environment"]["RAG_SYSTEM"] == "${RAG_SYSTEM:-v2}"


def test_a_changed_document_is_logged_and_does_not_stop_the_page(client, monkeypatch, caplog):
    def changed(version):
        raise RuntimeError("corpus differs from corpus.lock.json")

    monkeypatch.setattr(api, "verify_corpus", changed)
    with TestClient(api.app) as again:
        assert again.get("/health").json()["status"] == "ok"
    assert "differs" in caplog.text
