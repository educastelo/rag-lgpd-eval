"""Count how often the page would warn on the saved test answers. Not a quality metric."""

from __future__ import annotations

import json

from raglgpd.api import alert
from raglgpd.chunking import Chunk
from raglgpd.config import RESULTS
from raglgpd.download import verify_corpus
from raglgpd.evaluate_answers import load_records
from raglgpd.generate import Statement, quote_in_source
from raglgpd.ingest import load


def main() -> None:
    """Replay the page's check on every saved statement."""
    verify_corpus()
    corpus = load()
    result = {}
    for name in ("baseline", "structural+header+rerank"):
        total, warned = 0, []
        for record in load_records("test", name):
            for s in record["statements"]:
                src = record["sources"][s["source"] - 1]
                text = corpus[src["doc"]].text[src["start"] : src["end"]]
                chunk = Chunk(src["doc"], src["start"], src["end"], text, src["label"])
                ok = quote_in_source(s["quote"], text)
                total += 1
                if alert(Statement(s["text"], s["source"], s["quote"], ok), chunk, corpus):
                    warned.append(record["id"])
        result[name] = {"statements": total, "warned": len(warned), "questions": warned}
        print(name, len(warned), "of", total, warned)
    text = json.dumps(result, indent=1) + "\n"
    (RESULTS / "alerts_test.json").write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main()
