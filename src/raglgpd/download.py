"""Download the official documents and record URL, SHA-256 and date.

`corpus.lock.json` is committed. If a publisher changes a file, the download still works but
warns, because the published numbers were measured on the locked version.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import sys
import urllib.request

import yaml

from raglgpd.config import CORPUS_FILE, CORPUS_FILES, LOCKFILE, MANIFEST, RAW_DIR

USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) rag-lgpd-eval corpus downloader"
MAGIC = {"anpd_pdf": b"%PDF", "planalto_html": b"Art. 5", "eurlex_html": b'id="art_5"'}


def fetch(url: str, headers: dict[str, str]) -> tuple[bytes, str]:
    """Return the body and its Last-Modified header."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **headers})
    with urllib.request.urlopen(request, timeout=120) as response:
        return response.read(), response.headers.get("Last-Modified", "")


def stable(body: bytes, parser: str) -> bytes:
    """Drop what the Planalto firewall appends after `</html>`: a new token on every request.

    Without this the hash would differ on every download although the law did not change.
    """
    end = body.rfind(b"</html>")
    return body[: end + len(b"</html>")] if parser == "planalto_html" and end >= 0 else body


def verify_corpus(version: str = "v1") -> None:
    """Refuse to evaluate on a corpus different from the one behind the published numbers."""
    path = CORPUS_FILE if version == "v1" else CORPUS_FILES[version]
    key = "corpus_json" if version == "v1" else f"corpus_{version}_json"
    expected = json.loads(LOCKFILE.read_text())[key]["sha256"]
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise RuntimeError(
            f"data/{path.name} differs from corpus.lock.json. Run `rag ingest` to rebuild it. If "
            "the error stays, a publisher changed a document: `rag ingest --update-lock` accepts "
            "the change, and the results will not be comparable."
        )


def main(update_lock: bool = False, refresh: bool = False) -> int:
    """Download every missing document; return the number that differ from the lock file."""
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    documents = yaml.safe_load(MANIFEST.read_text(encoding="utf-8"))["documents"]
    lock = json.loads(LOCKFILE.read_text()) if LOCKFILE.exists() else {}
    changed = 0
    for doc in documents:
        target = RAW_DIR / doc["file"]
        locked = lock.get(doc["id"])
        present = hashlib.sha256(target.read_bytes()).hexdigest() if target.exists() else ""
        if locked and present == locked["sha256"]:
            print(f"{doc['id']}: already present")
            continue
        if present and not refresh:
            # Fetching again would not bring the old version back, and would fail offline.
            changed += 1
            print(f"{doc['id']}: WARNING local copy differs from the lock; kept", file=sys.stderr)
            continue
        body, modified = fetch(doc["url"], doc.get("headers", {}))
        # gov.br serves an HTML page with status 200 when a file moves, so check the content.
        if MAGIC[doc["parser"]] not in body:
            raise RuntimeError(f"{doc['id']}: unexpected content at {doc['url']}")
        body = stable(body, doc["parser"])
        temporary = target.with_suffix(".tmp")
        temporary.write_bytes(body)
        temporary.replace(target)
        digest = hashlib.sha256(body).hexdigest()
        if locked and locked["sha256"] != digest:
            changed += 1
            print(f"{doc['id']}: WARNING content differs from corpus.lock.json", file=sys.stderr)
        if update_lock or not locked:
            lock[doc["id"]] = {
                "url": doc["url"],
                "sha256": digest,
                "bytes": len(body),
                "last_modified": modified,
                "retrieved_at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
            }
        print(f"{doc['id']}: {len(body)} bytes sha256={digest[:12]}")
    LOCKFILE.write_text(json.dumps(lock, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return changed
