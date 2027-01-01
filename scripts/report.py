"""Fill the tables of the documents from `results/`, so no number is typed by hand.

`--check` fails when a document differs from what the result files produce; CI runs it.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

from raglgpd.metrics import bootstrap

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"

LABELS = {
    "en": {
        "config": "Configuration",
        "vs": "Compared with",
        "delta": "Δ recall in context (95% CI)",
        "answer_delta": "Paired difference",
        "part": "Seconds, p50 / p95",
        "retrieval": "Retrieval and reranking",
        "generation": "Generation",
        "total": "Total",
        "metric": "Metric",
        "seconds": "Generation time p50 / p95",
        "correct": "Answer contains all expected facts",
        "wrong_refusal": "Wrong refusal (answer existed)",
        "correct_refusal": "Correct refusal (no answer in corpus)",
        "evidence_in_context": "Evidence reached the LLM",
        "citation_precision": "Citations pointing at the expected passage",
        "citation_recall": "Expected evidence that was cited",
        "quote_literal": "Quotes that exist literally in the source",
        "numbers_supported": "Answers whose numbers all appear in the cited source",
        "statements_supported": "Statements supported, according to the LLM judge",
        "judge": "Judge test pairs",
        "right": "Judge was right (per question)",
        "pairs": "pairs",
        "cpu": "LLM on CPU",
        "gpu": "LLM on RTX 3060",
        "true": "True statement, right passage",
        "altered": "One fact altered",
        "other": "Passage from another question",
    },
    "pt": {
        "config": "Configuração",
        "vs": "Comparada com",
        "delta": "Δ recall no contexto (IC 95%)",
        "answer_delta": "Diferença pareada",
        "part": "Segundos, p50 / p95",
        "retrieval": "Busca e reordenação",
        "generation": "Geração",
        "total": "Total",
        "metric": "Métrica",
        "seconds": "Tempo de geração p50 / p95",
        "correct": "Resposta contém todos os fatos esperados",
        "wrong_refusal": "Recusa indevida (havia resposta)",
        "correct_refusal": "Recusa certa (sem resposta no corpus)",
        "evidence_in_context": "Evidência chegou ao LLM",
        "citation_precision": "Citações que apontam para o trecho esperado",
        "citation_recall": "Evidências esperadas que foram citadas",
        "quote_literal": "Trechos copiados que existem literalmente na fonte",
        "numbers_supported": "Respostas com todos os números presentes na fonte citada",
        "statements_supported": "Afirmações sustentadas, segundo o LLM juiz",
        "judge": "Pares de teste do juiz",
        "right": "Juiz acertou (por pergunta)",
        "pairs": "pares",
        "cpu": "LLM na CPU",
        "gpu": "LLM na RTX 3060",
        "true": "Afirmação verdadeira, trecho certo",
        "altered": "Um fato alterado",
        "other": "Trecho de outra pergunta",
    },
}
ANSWER_METRICS = [
    "correct",
    "wrong_refusal",
    "correct_refusal",
    "evidence_in_context",
    "citation_precision",
    "citation_recall",
    "quote_literal",
    "numbers_supported",
]


def read(name: str) -> dict[str, Any]:
    """Load a result file."""
    data: dict[str, Any] = json.loads((RESULTS / name).read_text(encoding="utf-8"))
    return data


def percent(value: dict[str, float]) -> str:
    """Mean, interval and sample size of a proportion."""
    low, high = 100 * value["low"], 100 * value["high"]
    return f"{100 * value['mean']:.0f}% ({low:.0f}–{high:.0f}, n={value['n']})"


def retrieval_table(split: str, lang: str) -> str:
    """One row per configuration."""
    t = LABELS[lang]
    data = read(f"retrieval_{split}.json")
    lines = [
        f"| {t['config']} | recall@{data['budget_words']}w | recall@5 | MRR | nDCG@10 "
        f"| {t['vs']} | {t['delta']} |",
        "|---|---|---|---|---|---|---|",
    ]
    for name, row in data["rows"].items():
        s = row["summary"]
        cells = [f"{s[m]['mean']:.2f}" for m in ("recall@budget", "recall@5", "mrr", "ndcg@10")]
        delta = "–"
        if "delta" in row:
            d = row["delta"]["recall@budget"]
            delta = f"{d['mean']:+.2f} ({d['low']:+.2f} to {d['high']:+.2f})"
            delta = delta.replace(" to ", " a ") if lang == "pt" else delta
        reference = row["compared_with"] or "–"
        lines.append(f"| {name} | {' | '.join(cells)} | {reference} | {delta} |")
    return "\n".join(lines)


def paired(data: dict[str, Any], names: list[str], metric: str) -> str:
    """Second configuration minus the first, over questions where both have the metric.

    A refused question has no citation to score, so citation rows can use fewer pairs.
    """
    a, b = (data[n]["per_question"] for n in names)
    d = bootstrap([b[q][metric] - a[q][metric] for q in a if metric in a[q] and metric in b[q]])
    mean, low, high = (100 * d[k] for k in ("mean", "low", "high"))
    return f"{mean:+.0f} pp ({low:+.0f}, {high:+.0f}; n={d['n']})"


def latency_table(lang: str) -> str:
    """End-to-end timings of the running application."""
    t = LABELS[lang]
    runs = [read(f"latency_{name}.json") for name in ("cpu", "llm-gpu")]
    heads = [f"{t[k]} (n={r['questions']})" for k, r in zip(("cpu", "gpu"), runs, strict=True)]
    lines = [f"| {t['part']} | {' | '.join(heads)} |", "|---|---|---|"]
    for part in ("retrieval", "generation", "total"):
        cells = [f"{r['seconds'][part]['p50']:.1f} / {r['seconds'][part]['p95']:.1f}" for r in runs]
        lines.append(f"| {t[part]} | {' | '.join(cells)} |")
    return "\n".join(lines)


def answers_table(split: str, lang: str) -> str:
    """One column per configuration."""
    t = LABELS[lang]
    data, judged = read(f"answers_{split}.json"), read(f"judge_{split}.json")
    names = list(data)
    lines = [
        f"| {t['metric']} | " + " | ".join(names) + f" | {t['answer_delta']} |",
        "|---" * (len(names) + 2) + "|",
    ]
    for m in ANSWER_METRICS:
        cells = [percent(data[n]["metrics"][m]) for n in names]
        lines.append(f"| {t[m]} | {' | '.join(cells)} | {paired(data, names, m)} |")
    supported = [percent(judged[n]["statements_supported"]) for n in names]
    lines.append(f"| {t['statements_supported']} | " + " | ".join(supported) + " | – |")
    times = [data[n]["generation_seconds"] for n in names]
    lines.append(
        f"| {t['seconds']} | "
        + " | ".join(f"{x['p50']:.1f} s / {x['p95']:.1f} s" for x in times)
        + " | – |"
    )
    return "\n".join(lines)


def judge_table(lang: str) -> str:
    """Measured reliability of the judge."""
    t = LABELS[lang]
    lines = [f"| {t['judge']} | {t['right']} |", "|---|---|"]
    for kind, value in read("judge_validation.json")["accuracy_by_kind"].items():
        lines.append(f"| {t[kind]} | {percent(value)}, {value['pairs']} {t['pairs']} |")
    return "\n".join(lines)


def corrections_table() -> str:
    """Every published number that a correction changed, old and new."""
    lines = ["| Result | Before | After |", "|---|---|---|"]
    for name in ("judge_validation", "judge_test"):
        old, new = read(f"round1/{name}.json"), read(f"{name}.json")
        if name == "judge_validation":
            for kind, value in new["accuracy_by_kind"].items():
                before = percent(old["accuracy_by_kind"][kind])
                lines.append(f"| Judge right, {kind} pairs | {before} | {percent(value)} |")
            continue
        for config in new:
            for metric in ("statements_supported", "answers_fully_supported"):
                cells = [percent(x[config][metric]) for x in (old, new)]
                lines.append(f"| Judge, test, {config}, {metric} | {' | '.join(cells)} |")
    for split in ("tune", "test"):
        old, new = read(f"round1/answers_{split}.json"), read(f"answers_{split}.json")
        changed = 0
        for config in new:
            for metric, value in new[config]["metrics"].items():
                if value != old[config]["metrics"][metric]:
                    changed += 1
                    before = percent(old[config]["metrics"][metric])
                    lines.append(
                        f"| Answers, {split}, {config}, {metric} | {before} | {percent(value)} |"
                    )
        if not changed:
            lines.append(f"| Answers, {split}, all metrics | no change | no change |")
    old, new = read("round1/retrieval_tune.json")["rows"], read("retrieval_tune.json")["rows"]
    for config, row in new.items():
        pairs = [
            (m, old[config]["summary"][m]["mean"], row["summary"][m]["mean"])
            for m in ("recall@budget", "recall@5", "ndcg@10")
        ]
        lines += [
            f"| Retrieval, tune, {config}, {m} | {a:.3f} | {b:.3f} |" for m, a, b in pairs if a != b
        ]
    return "\n".join(lines)


GROUPS = {
    "handled": ("All questions, handled correctly", "Todas as perguntas, tratadas corretamente"),
    "answers": ("With an answer in the documents", "Com resposta nos documentos"),
    "refusals": ("Without an answer (refusal expected)", "Sem resposta (o certo é recusar)"),
    "author Gemini 4": (
        "Answerable, one passage, by Gemini",
        "Com resposta, um trecho, do Gemini",
    ),
    "two passages": (
        "Answerable, two passages, by Kimi",
        "Com resposta, dois trechos, do Kimi",
    ),
    "author Kimi K3.1 Pro": (
        "All questions by Kimi, with and without an answer",
        "Todas as do Kimi, com e sem resposta",
    ),
}


def local(text: str, lang: str) -> str:
    """Decimal comma in Portuguese."""
    return re.sub(r"(?<=\d)\.(?=\d)", ",", text) if lang == "pt" else text


def share(value: dict[str, float]) -> str:
    """Count, percentage and interval."""
    n, mean, low, high = value["n"], value["mean"], value["low"], value["high"]
    # Resampling identical values gives no interval, so these two cases use the exact limit.
    if mean == 1:
        low = 0.025 ** (1 / n)
    elif mean == 0:
        high = 1 - 0.025 ** (1 / n)
    return f"{round(mean * n)}/{n}, {100 * mean:.1f}% ({100 * low:.1f}–{100 * high:.1f})"


def change(value: dict[str, float], lang: str) -> str:
    """Paired difference in percentage points."""
    to = "a" if lang == "pt" else "to"
    mean, low, high = (100 * value[k] for k in ("mean", "low", "high"))
    return f"{mean:+.1f} pp ({low:+.1f} {to} {high:+.1f})"


def test_v2_table(lang: str) -> str:
    """Verdicts of the judges on the test of version 2, and the registered criterion."""
    data, pt = read("test_v2/test_v2_judged.json"), lang == "pt"
    head = "Tratadas corretamente (IC 95%)" if pt else "Handled correctly (95% CI)"
    lines = [f"| {head} | baseline | v1 | v2 | v2 − baseline |", "|---" * 5 + "|"]
    for group, names in GROUPS.items():
        cells = [share(data["systems"][group][s]) for s in ("baseline", "v1", "v2")]
        cells.append(change(data["differences"]["v2-baseline"][group], lang))
        lines.append(f"| {names[pt]} | {' | '.join(cells)} |")
    met = data["improvement"]
    verdict = ("sim" if met else "não") if pt else ("yes" if met else "no")
    text = "Critério registrado atendido" if pt else "Registered criterion met"
    return local("\n".join([*lines, "", f"**{text}: {verdict}.**"]), lang)


def side_v2_table(lang: str) -> str:
    """Measurements of the same run that do not come from the judges."""
    data, dev = read("test_v2/test_v2_scores.json"), read("dev/questions_scores.json")
    pt, names = lang == "pt", ("baseline", "v1", "v2")
    head = "Outras medidas da mesma execução" if pt else "Other measurements of the same run"
    rows = {
        ("Wrong refusals (an answer existed)", "Recusas indevidas (havia resposta)"): [
            share(data[s]["metrics"]["wrong_refusal"]) for s in names
        ],
        ("Expected evidence that reached the LLM", "Evidência esperada que chegou ao LLM"): [
            f"{100 * data[s]['metrics']['evidence_in_context']['mean']:.1f}%" for s in names
        ],
        ("Automatic score, this test", "Nota automática, neste teste"): [
            f"{100 * data[s]['metrics']['handled']['mean']:.1f}%" for s in names
        ],
        (
            "Automatic score, 60 development questions",
            "Nota automática, 60 perguntas de desenvolvimento",
        ): [f"{100 * dev[s]['metrics']['handled']['mean']:.1f}%" for s in names],
        ("Seconds per question, p50 / p95", "Segundos por pergunta, p50 / p95"): [
            f"{data[s]['seconds']['total']['p50']:.1f} / {data[s]['seconds']['total']['p95']:.1f}"
            for s in names
        ],
    }
    lines = [f"| {head} | baseline | v1 | v2 |", "|---" * 4 + "|"]
    lines += [f"| {label[pt]} | {' | '.join(cells)} |" for label, cells in rows.items()]
    return local("\n".join(lines), lang)


def main() -> int:
    """Rewrite or check the documents with generated tables."""
    stale = 0
    documents: dict[str, dict[str, str]] = {
        "docs/CORRECTIONS.md": {"corrections": corrections_table()}
    }
    for suffix, lang in (("", "en"), (".pt-BR", "pt")):
        documents[f"README{suffix}.md"] = {
            "test-v2": test_v2_table(lang),
            "side-v2": side_v2_table(lang),
        }
        documents[f"docs/VERSION_1{suffix}.md"] = {
            "retrieval-tune": retrieval_table("tune", lang),
            "retrieval-test": retrieval_table("test", lang),
            "answers-test": answers_table("test", lang),
            "judge": judge_table(lang),
            "latency": latency_table(lang),
        }
    for file, blocks in documents.items():
        path = ROOT / file
        text = path.read_text(encoding="utf-8")
        for name, table in blocks.items():
            pattern = rf"(<!-- {name} -->\n).*?(<!-- /{name} -->)"
            text, count = re.subn(
                pattern, lambda m, b=table: f"{m[1]}{b}\n{m[2]}", text, flags=re.DOTALL
            )
            if count != 1:
                raise ValueError(f"{file}: marker {name} found {count} times")
        if text != path.read_text(encoding="utf-8"):
            stale += 1
            if "--check" in sys.argv:
                print(f"{file} does not match results/; run scripts/report.py")
            else:
                path.write_text(text, encoding="utf-8")
    return stale if "--check" in sys.argv else 0


if __name__ == "__main__":
    sys.exit(main())
