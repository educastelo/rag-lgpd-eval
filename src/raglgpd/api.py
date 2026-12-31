"""HTTP API and web page."""

from __future__ import annotations

import os
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from threading import Lock
from typing import Any

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from raglgpd.config import CORPUS_FILE, LLM_URL
from raglgpd.evaluate import BUDGET_WORDS, CONFIGS
from raglgpd.generate import answer
from raglgpd.ingest import load
from raglgpd.models import Embedder, Reranker
from raglgpd.retrieve import Retriever, take_budget

DISCLAIMER = (
    "Projeto de demonstração. Não é aconselhamento jurídico e pode errar: confira sempre a fonte."
)
RETRIEVAL = os.environ.get("RETRIEVAL", "structural+header+rerank")

state: dict[str, Any] = {}
# The models are not thread-safe, and one local LLM answers one question at a time anyway.
lock = Lock()


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Build the index before accepting traffic."""
    if not CORPUS_FILE.exists():
        raise RuntimeError("corpus missing: run `rag download` and `rag ingest` first")
    config = next(c for c, _ in CONFIGS if c.name == RETRIEVAL)
    state["corpus"] = load()
    state["retriever"] = Retriever(
        state["corpus"], config, Embedder(), Reranker() if config.rerank else None
    )
    yield
    state.clear()


app = FastAPI(title="rag-lgpd-eval", description=DISCLAIMER, lifespan=lifespan)


class Ask(BaseModel):
    """A question in natural language."""

    question: str = Field(min_length=5, max_length=500)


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


class Reply(BaseModel):
    """Answer with sources and timing."""

    answerable: bool
    answer: str
    statements: list[Claim]
    sources: list[Source]
    retrieval_ms: int
    generation_ms: int
    disclaimer: str = DISCLAIMER


@app.get("/", include_in_schema=False)
def page() -> FileResponse:
    """Serve the single page."""
    return FileResponse(Path(__file__).parent / "static" / "index.html")


@app.get("/health")
def health() -> dict[str, str]:
    """Readiness of the index; the LLM is checked separately when asked."""
    return {"status": "ok" if "retriever" in state else "starting", "retrieval": RETRIEVAL}


@app.post("/ask")
def ask(body: Ask) -> Reply:
    """Answer a question, always citing the passages used."""
    corpus = state["corpus"]
    with lock:
        started = time.perf_counter()
        sources = take_budget(state["retriever"].search(body.question), BUDGET_WORDS)
        retrieval_ms = round((time.perf_counter() - started) * 1000)
        try:
            result = answer(body.question, sources, corpus)
        except httpx.HTTPError as error:
            raise HTTPException(503, f"LLM server unavailable at {LLM_URL}") from error
    cited = {s.source for s in result.statements}
    return Reply(
        answerable=result.answerable,
        answer=result.text,
        statements=[Claim(**s.__dict__) for s in result.statements],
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
        generation_ms=round(result.seconds * 1000),
    )
