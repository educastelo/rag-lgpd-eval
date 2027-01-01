"""Write the table of version 2 experiments from the scores saved by `rag score`.

Usage: python scripts/v2_table.py results/dev/questions_scores.json results/dev/README.md

Picking the best of many systems on 60 questions flatters the winner. The last lines measure by
how much: the best system of four fifths of the questions is scored on the fifth left out.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import numpy as np

from raglgpd.systems import SYSTEMS

FOLDS, ROUNDS, SEED = 5, 200, 13


def share(value: dict[str, float]) -> str:
    """Show a proportion as a count, which is easier to read than a percentage at this size."""
    return f"{round(value['mean'] * value['n'])}/{value['n']}"


def table(scores: dict[str, Any]) -> list[str]:
    """One row per system, compared with its own reference."""
    lines = [
        "| System | Compared with | Handled | Correct answers | Correct refusals "
        "| Wrong refusals | Evidence in context | Δ handled (95% CI) | Gained / lost | p50 s |",
        "|---" * 10 + "|",
    ]
    for name, row in scores.items():
        m = row["metrics"]
        delta = moved = "–"
        if "difference" in row:
            d = row["difference"]["handled"]
            delta = f"{100 * d['mean']:+.0f} pp ({100 * d['low']:+.0f} to {100 * d['high']:+.0f})"
            base = scores[row["compared_with"]]["per_question"]
            change = [v["handled"] - base[i]["handled"] for i, v in row["per_question"].items()]
            moved = f"{change.count(1.0)} / {change.count(-1.0)}"
        lines.append(
            f"| {name} | {row['compared_with'] or '–'} | {share(m['handled'])} "
            f"| {share(m['correct'])} | {share(m['correct_refusal'])} "
            f"| {share(m['wrong_refusal'])} | {m['evidence_in_context']['mean']:.2f} "
            f"| {delta} | {moved} | {row['seconds']['total']['p50']:.1f} |"
        )
    return lines


def selection(scores: dict[str, Any]) -> tuple[float, float]:
    """Score of the best system on all questions, and of the best-of-the-rest on unseen folds."""
    ids = sorted(next(iter(scores.values()))["per_question"])
    data = np.array([[s["per_question"][i]["handled"] for i in ids] for s in scores.values()])
    rng = np.random.default_rng(SEED)
    unseen = []
    for _ in range(ROUNDS):
        for fold in np.array_split(rng.permutation(len(ids)), FOLDS):
            rest = np.setdiff1d(np.arange(len(ids)), fold)
            unseen.append(data[data[:, rest].mean(axis=1).argmax(), fold].mean())
    return float(data.mean(axis=1).max()), float(np.mean(unseen))


def main() -> None:
    """Read the scores and write the page."""
    source, target = Path(sys.argv[1]), Path(sys.argv[2])
    scores = json.loads(source.read_text(encoding="utf-8"))
    scores = {name: scores[name] for name in SYSTEMS if name in scores}
    best, unseen = selection(scores)
    lines = [
        *table(scores),
        "",
        f"Best system on all questions: {100 * best:.1f}% handled. Chosen on four fifths and "
        f"measured on the rest ({FOLDS} folds, {ROUNDS} rounds): {100 * unseen:.1f}%.",
    ]
    start, end = "<!-- table -->", "<!-- /table -->"
    text = target.read_text(encoding="utf-8") if target.exists() else f"{start}\n{end}\n"
    before, rest = text.split(start)
    after = rest.split(end)[1]
    target.write_text(before + "\n".join([start, *lines, end]) + after, encoding="utf-8")


if __name__ == "__main__":
    main()
