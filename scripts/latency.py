"""Measure the running application end to end and save the timings in `results/`.

Usage: python scripts/latency.py <label> <url> <number of questions> "<hardware description>"

It uses tuning questions only: timing does not need the test split, so the test stays untouched.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import httpx
import numpy as np
import yaml

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    """Ask the questions one at a time, as a single user would."""
    label, url, count, hardware = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
    tune = set(json.loads((ROOT / "eval" / "split.json").read_text(encoding="utf-8"))["tune"])
    data = yaml.safe_load((ROOT / "eval" / "questions.yaml").read_text(encoding="utf-8"))
    items = data if isinstance(data, list) else data["questions"]
    questions = [q for q in items if q["id"] in tune][:count]
    # The first request pays for lazy initialisation and is not counted.
    httpx.post(f"{url}/ask", json={"question": "O que é dado pessoal?"}, timeout=1800)
    rows = []
    for q in questions:
        started = time.perf_counter()
        response = httpx.post(f"{url}/ask", json={"question": q["question"]}, timeout=1800)
        response.raise_for_status()
        body = response.json()
        rows.append(
            {
                "id": q["id"],
                "retrieval": body["retrieval_ms"] / 1000,
                "generation": body["generation_ms"] / 1000,
                "check": body["check_ms"] / 1000,
                "total": time.perf_counter() - started,
            }
        )
        print(rows[-1], flush=True)
    summary = {
        part: {f"p{p}": float(np.percentile([r[part] for r in rows], p)) for p in (50, 95)}
        for part in ("retrieval", "generation", "check", "total")
    }
    result = {"hardware": hardware, "questions": len(rows), "seconds": summary, "rows": rows}
    target = ROOT / "results" / f"latency_{label}.json"
    target.write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
