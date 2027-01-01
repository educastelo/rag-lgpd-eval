"""Paths and pinned model identifiers shared by every command."""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(os.environ.get("RAG_HOME", Path(__file__).resolve().parents[2]))
RAW_DIR = ROOT / "data" / "raw"
CACHE_DIR = ROOT / "data" / "cache"
CORPUS_FILE = ROOT / "data" / "corpus.json"
# Version 2 leaves out pages without content. It is a second file because the results of version 1
# only mean something on the corpus they were measured on.
CORPUS_FILES = {"v1": CORPUS_FILE, "v2": ROOT / "data" / "corpus_v2.json"}
MANIFEST = ROOT / "corpus.yaml"
LOCKFILE = ROOT / "corpus.lock.json"
QUESTIONS = ROOT / "eval" / "questions.yaml"
TEST_V2 = ROOT / "eval" / "test_v2.yaml"
# Point this elsewhere to reproduce a run without touching the published results.
RESULTS = Path(os.environ.get("RAG_RESULTS", ROOT / "results"))

# Revisions are pinned because a silent model update would change every number in the README.
EMBED_MODEL = "BAAI/bge-m3"
EMBED_REVISION = "5617a9f61b028005a4858fdac845db406aefb181"
RERANK_MODEL = "BAAI/bge-reranker-v2-m3"
RERANK_REVISION = "953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e"

LLM_URL = os.environ.get("LLM_URL", "http://127.0.0.1:8081")
QDRANT_URL = os.environ.get("QDRANT_URL", "")
DEVICE = os.environ.get("RAG_DEVICE", "cpu")
THREADS = int(os.environ.get("OMP_NUM_THREADS", "6"))
