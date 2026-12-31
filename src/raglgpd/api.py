"""HTTP API and web page."""

from __future__ import annotations

import asyncio
import logging
import os
import re
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import httpx
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field, field_validator
from starlette.middleware.base import RequestResponseEndpoint
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from raglgpd.chunking import Chunk
from raglgpd.config import CORPUS_FILES, LLM_URL
from raglgpd.download import verify_corpus
from raglgpd.generate import Statement, weak_support
from raglgpd.ingest import Document, load
from raglgpd.models import Embedder, Reranker
from raglgpd.retrieve import Retriever
from raglgpd.systems import SYSTEMS, served_model

DISCLAIMER = (
    "Projeto de demonstração. Não é aconselhamento jurídico e pode errar: confira sempre a fonte. "
    "Uma citação que existe não prova que a afirmação esteja certa."
)
# A complete system, not loose settings: what people use must be something that was measured.
SYSTEM = SYSTEMS[os.environ.get("RAG_SYSTEM", "v2")]

# Room for 500 characters even when every one is escaped in JSON.
MAX_BODY = 8_192
# One question runs and the others wait. On CPU each takes minutes, so a long queue helps nobody.
MAX_PENDING = 4

log = logging.getLogger(__name__)
state: dict[str, Any] = {}


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Build the index before accepting traffic."""
    if not CORPUS_FILES[SYSTEM.corpus].exists():
        raise RuntimeError("corpus missing: run `rag download` and `rag ingest` first")
    try:
        verify_corpus(SYSTEM.corpus)
    except RuntimeError as error:
        # A publisher may change a page at any time. That should not stop the page from working, but
        # whoever runs it must know that the published numbers no longer describe it.
        log.warning("%s", error)
    state["corpus"] = load(SYSTEM.corpus)
    state["retriever"] = Retriever(
        state["corpus"],
        SYSTEM.retrieval,
        Embedder(),
        Reranker() if SYSTEM.retrieval.rerank else None,
    )
    # Models load on first use. One search here loads them before the app reports itself healthy,
    # so no person waits for a download inside a question.
    state["retriever"].search("dados pessoais")
    # The models are not thread-safe, and one local LLM answers one question at a time anyway.
    state["turn"] = asyncio.Lock()
    state["pending"] = 0
    yield
    state.clear()


app = FastAPI(title="rag-lgpd-eval", description=DISCLAIMER, lifespan=lifespan)


class LimitBody:
    """Reject large bodies while they arrive, before any of it is parsed or echoed."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Buffer at most MAX_BODY bytes, then hand the request on."""
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        body, more = b"", True
        while more:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            body += message.get("body", b"")
            more = message.get("more_body", False)
            if len(body) > MAX_BODY:
                reply = JSONResponse({"detail": "Pedido grande demais."}, 413)
                await reply(scope, receive, send)
                return
        delivered = False

        async def replay() -> Message:
            nonlocal delivered
            if delivered:
                return await receive()
            delivered = True
            return {"type": "http.request", "body": body, "more_body": False}

        await self.app(scope, replay, send)


app.add_middleware(LimitBody)


@app.middleware("http")
async def headers(request: Request, call_next: RequestResponseEndpoint) -> Response:
    """Forbid framing, so another site cannot dress the page as its own."""
    response = await call_next(request)
    response.headers["Content-Security-Policy"] = "frame-ancestors 'none'"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@app.exception_handler(RequestValidationError)
async def invalid(_: Request, __: Exception) -> JSONResponse:
    """Explain the rule without repeating the input, as the default handler does."""
    return JSONResponse({"detail": "Envie uma pergunta com 5 a 500 caracteres."}, 422)


class Ask(BaseModel):
    """A question in natural language."""

    question: str = Field(max_length=500)

    @field_validator("question")
    @classmethod
    def tidy(cls, value: str) -> str:
        """Make the question one line of plain text.

        Line breaks could imitate the numbered sources of the prompt, and Qwen reads "/think" as
        a command. This narrows prompt injection; it does not prevent it.
        """
        value = " ".join(re.sub(r"/(no_)?think\b", " ", value).split())
        if len(value) < 5:
            raise ValueError("too short")
        return value


class Source(BaseModel):
    """A passage shown to the model."""

    number: int
    document: str
    label: str
    url: str
    text: str
    cited: bool


class Claim(BaseModel):
    """One statement with its citation."""

    text: str
    source: int
    quote: str
    quote_ok: bool
    alert: str


class Reply(BaseModel):
    """Answer with sources and timing."""

    answerable: bool
    answer: str
    statements: list[Claim]
    sources: list[Source]
    retrieval_ms: int
    generation_ms: int
    check_ms: int
    removed: int
    disclaimer: str = DISCLAIMER


# Both routes below are coroutines on purpose: they never wait for a worker thread, so the health
# check still answers while a question takes minutes on CPU.
@app.get("/", include_in_schema=False)
async def page() -> FileResponse:
    """Serve the single page."""
    return FileResponse(Path(__file__).parent / "static" / "index.html")


@app.get("/health")
async def health() -> dict[str, str]:
    """Readiness of the index; the LLM is checked separately when asked."""
    return {"status": "ok" if "retriever" in state else "starting", "system": SYSTEM.name}


def alert(statement: Statement, chunk: Chunk, corpus: dict[str, Document]) -> str:
    """Text shown when the citation deserves suspicion. Empty does not mean verified."""
    if not statement.quote_ok:
        return "O trecho citado não foi encontrado literalmente na fonte."
    source = f"{corpus[chunk.doc_id].short} {chunk.label} {chunk.text}"
    if weak_support(statement.text, source):
        return (
            "O trecho existe, mas tem pouco em comum com a afirmação. Pode tratar de outro assunto."
        )
    return ""


class WrongModel(RuntimeError):
    """The LLM server runs a model other than the one the system was measured with."""


def reply_to(question: str) -> Reply:
    """Retrieve, generate and check, exactly as in the evaluation. Runs in a worker thread."""
    corpus = state["corpus"]
    # Another model would answer under the name of a system whose numbers it does not have. The
    # server cannot change its model while it runs, so asking until the first match is enough.
    if not state.get("model_ok"):
        served = served_model()
        if served != SYSTEM.model:
            raise WrongModel(f"{SYSTEM.name} needs {SYSTEM.model}, but the server has {served}")
        state["model_ok"] = True
    started = time.perf_counter()
    sources = SYSTEM.retrieve(state["retriever"], question)
    retrieval_ms = round((time.perf_counter() - started) * 1000)
    result, draft, verdicts = SYSTEM.respond(question, sources, corpus)
    cited = {s.source for s in result.statements}
    return Reply(
        answerable=result.answerable,
        answer=result.text,
        statements=[
            Claim(**s.__dict__, alert=alert(s, sources[s.source - 1], corpus))
            for s in result.statements
        ],
        sources=[
            Source(
                number=i,
                document=corpus[c.doc_id].short,
                label=c.label,
                url=corpus[c.doc_id].url,
                text=c.text,
                cited=i in cited,
            )
            for i, c in enumerate(sources, start=1)
        ],
        retrieval_ms=retrieval_ms,
        generation_ms=round(draft.seconds * 1000),
        check_ms=round(verdicts.seconds * 1000) if verdicts else 0,
        removed=len(draft.statements) - len(result.statements),
    )


@app.post("/ask")
async def ask(body: Ask) -> Reply:
    """Answer a question, always citing the passages used."""
    if state["pending"] >= MAX_PENDING:
        raise HTTPException(429, "Há perguntas demais na fila. Tente de novo em alguns minutos.")
    state["pending"] += 1
    try:
        async with state["turn"]:
            return await run_in_threadpool(reply_to, body.question)
    except WrongModel as error:
        log.error("%s", error)
        raise HTTPException(503, "O modelo de linguagem não é o deste sistema.") from error
    except httpx.HTTPStatusError as error:
        if error.response.status_code == 503:  # llama.cpp answers this while it loads the model
            raise HTTPException(503, "O modelo de linguagem ainda está carregando.") from error
        log.exception("the LLM server refused the request")
        raise HTTPException(502, "O modelo de linguagem recusou o pedido.") from error
    except httpx.HTTPError as error:
        # The internal address stays in the log.
        log.exception("no answer from the LLM server at %s", LLM_URL)
        raise HTTPException(503, "O modelo de linguagem está indisponível.") from error
    finally:
        state["pending"] -= 1
