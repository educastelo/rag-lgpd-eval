# rag-lgpd-eval

[Português](README.pt-BR.md)

Question answering in Portuguese over the Brazilian data protection law (LGPD), five guides from the
Brazilian data protection agency (ANPD) and the EU AI Act. Every statement cites a passage, and the system
must refuse when the documents have no answer. Everything runs locally with open models.

The repository is mainly about measurement: what changed between versions, how often the answers are wrong,
and what the wrong ones look like.

![A question answered with citations](docs/screenshot.png)

> Demonstration project. It is not legal advice and it makes mistakes. A citation marked as found only means
> that the quoted words exist in the source. **It does not mean that the statement is true.**

## Result of version 2

Version 2 was chosen on 60 development questions, frozen, and run once on 157 new questions next to the two
systems of version 1. It handles more questions correctly than the baseline. It still fails half of the
questions that have an answer.

<!-- test-v2 -->
| Handled correctly (95% CI) | baseline | v1 | v2 | v2 − baseline |
|---|---|---|---|---|
| All questions, handled correctly | 68/157, 43.3% (35.7–51.0) | 70/157, 44.6% (36.9–52.2) | 104/157, 66.2% (58.6–73.9) | +22.9 pp (+14.6 to +31.2) |
| With an answer in the documents | 29/105, 27.6% (19.0–36.2) | 25/105, 23.8% (16.2–32.4) | 52/105, 49.5% (40.0–59.0) | +21.9 pp (+11.4 to +32.4) |
| Without an answer (refusal expected) | 39/52, 75.0% (63.5–86.5) | 45/52, 86.5% (76.9–94.2) | 52/52, 100.0% (93.2–100.0) | +25.0 pp (+13.5 to +36.5) |
| Answerable, one passage, by Gemini | 29/72, 40.3% (29.2–51.4) | 24/72, 33.3% (22.2–44.4) | 48/72, 66.7% (55.6–77.8) | +26.4 pp (+12.5 to +41.7) |
| Answerable, two passages, by Kimi | 0/33, 0.0% (0.0–10.6) | 1/33, 3.0% (0.0–9.1) | 4/33, 12.1% (3.0–24.2) | +12.1 pp (+3.0 to +24.2) |
| All questions by Kimi, with and without an answer | 39/85, 45.9% (35.3–56.5) | 46/85, 54.1% (43.5–64.7) | 56/85, 65.9% (55.3–75.3) | +20.0 pp (+11.8 to +28.2) |

**Registered criterion met: yes.**
<!-- /test-v2 -->

"Handled correctly" is strict: **every** fact required by the expected answer must be present and nothing may
contradict the documents. When there is no answer, the system must say so. The rows by author overlap with
the others.

The [protocol](docs/PROTOCOL_V2.md) was committed before the test. It calls version 2 an improvement only if
the interval of `v2` minus `baseline` is above zero for all questions, and neither answers nor refusals fall
by more than 5 points.

<!-- side-v2 -->
| Other measurements of the same run | baseline | v1 | v2 |
|---|---|---|---|
| Wrong refusals (an answer existed) | 5/105, 4.8% (1.0–9.5) | 7/105, 6.7% (1.9–12.4) | 9/105, 8.6% (3.8–14.3) |
| Expected evidence that reached the LLM | 64.8% | 78.0% | 78.5% |
| Automatic score, this test | 49.0% | 52.9% | 72.6% |
| Automatic score, 60 development questions | 71.7% | 75.0% | 95.0% |
| Seconds per question, p50 / p95 | 4.8 / 7.3 | 16.3 / 20.9 | 22.6 / 33.3 |
<!-- /side-v2 -->

### What this result does not show

- **Better answers are only shown on the questions written by Gemini.** On the 33 answerable questions by
  Kimi, version 2 goes from 0 to 4 right. That is not enough evidence (exact McNemar test, p = 0.12;
  the interval in the table is not reliable with so few right answers). All of those need two passages, so
  the test cannot tell a harder type of question from an advantage of Gemma, the generator, on questions
  by Gemini, from the same company. The overall gain does not depend on Gemini, but 13 of the 17
  questions gained on Kimi's part are refusals.
- **Questions that need two passages remain bad**: 4 of 33. The LLM receives only 51% of the evidence they
  need, against 49% in version 1.
- **Half of the answerable questions fail**: 53 of 105. In 44 the answer is incomplete or wrong, and 9 are
  refused although the answer exists.
- **Wrong refusals did not improve**: 5, 7 and 9. Four of the 9 come from the new checking step.
- **It is slow**: the median is 4.7 times that of the baseline.
- **100% of refusals means 52 questions**, so the true rate may be as low as 93%. Ten are far from the
  subject and the baseline also refuses all of them. On the 42 closer ones the count goes from 29 to 42.
- **Development was optimistic**: 95.0% there and 72.6% here, with the same automatic score.
- **Version 1 did not beat the baseline**: +1.3 points (-4.5 to +7.0).
- **Retrieval hardly explains the gain over version 1.** The evidence that reaches the LLM is almost the same.
  The gain comes from generator, prompt and checking step together, and the test does not separate them.

### Who wrote and judged the test

AI did, with no expert review. Gemini 4 and Kimi K3.1 Pro wrote the questions and expected answers. Three
Claude models (Fable 5.2, Opus 5.6, Sonnet 5.6) reviewed the labels before the run and judged the answers
without knowing which system wrote each one; the majority decides. The system was built, and the result
audited, by Claude models too. Judges, builder and auditor come from one company and can share blind spots.

Some required facts go beyond what the question asks (error 4 below). This lowers every score and favours
systems that write more: the baseline is limited to three statements and version 2 to eight. The audit,
which is not in this repository, estimated that this is far from enough to change the verdict.

## Four real errors of version 2

**1. Two passages, one found (k011).** *Is the balancing test enough when the ANPD asks for an impact report,
and what is the minimum content of the report?* The system said that "the sources do not specify a fixed
minimum content". Article 38 of the LGPD does. Only the guide was retrieved, and a gap in the
context became a claim about the documents.

**2. Wrong refusal (n043).** *Which criteria must be present at the same time for joint controllership?* The
ANPD guide lists three. The labelled passage did not reach the LLM, the draft only said that all criteria
must be met, and the checking step turned it into a refusal.

**3. Right quote, wrong statement (n034).** *Are open source general-purpose AI models exempt from any
obligation?* The system said that the exemption covers copyright policy and the training summary, items c and
d of article 53. Its own quote says a and b, the technical documentation. The quote is real, so the automatic
check passed, and the checking step approved it. The same mistake appears in n016.

**4. Omission, with a demanding label (n019).** *Must a company tell employees before using a high-risk AI
system at work?* The system said yes and mentioned the workers, but left out their representatives. The
question did not ask about them; the expected answer requires them.

## How it works

```mermaid
flowchart LR
  subgraph Index
    D[Official sites] -->|download, hash| P[Parser] --> C[Chunks: article, annex or page] --> E[bge-m3] --> Q[(Qdrant)]
  end
  subgraph Answer
    U[Question] --> S[Top 30 by vector, per law if both are named] --> R[bge-reranker-v2-m3] --> B[1,200 words]
    B --> L[Gemma 4 12B, JSON grammar] --> K[Same model checks each statement] --> V[Quote compared with source] --> A[Answer or refusal]
  end
  Q --> S
```

Changes from version 1:

- Gemma 4 12B instead of Qwen3 8B, with up to eight statements instead of three.
- One search per law when a question names both.
- No credits, contents or empty pages in the index.
- A second call to the same model, which can only remove statements or refuse.

How each one was chosen, and what did not help: [`results/dev`](results/dev/README.md). Code compares each
quote with its source. The page also warns when a statement shares few words with its passage; no warning does
not mean verified.

## Run

```bash
docker compose up
```

Then open http://localhost:8000. The page and the API serve version 2. The first start downloads about 12 GB
and builds the index. It runs on CPU, with memory limits that add up to 16 GB. Three questions
took 2, 4 and 6 minutes on the development machine, so on CPU it is a demonstration, not something to wait for. These are manual observations with no record in `results/`. Set `PORT` if 8000 is
taken. `RAG_SYSTEM=v2-no-rerank` skips the reranker: faster, and worse on the development questions (53 of 60
against 57).

With an NVIDIA GPU and the NVIDIA Container Toolkit:
`docker compose -f compose.yaml -f compose.gpu.yaml up`. **That file has only been validated for syntax.**
The GPU numbers come from `scripts/llm.sh`, which runs the same image with the host driver mounted, on an
RTX 3060 with 12 GB. On CPU the wording can differ: of those
three answers, two were worded differently from the GPU ones (also a manual observation).

<details><summary>Reproduce the evaluation</summary>

```bash
python3.12 -m venv .venv
.venv/bin/pip install -c constraints.txt torch --index-url https://download.pytorch.org/whl/cpu
.venv/bin/pip install -c constraints.txt -e ".[dev]"
.venv/bin/rag download && .venv/bin/rag ingest && .venv/bin/rag check
.venv/bin/python scripts/fetch_models.py
# Answers (about two hours on the GPU above). Repeating the command resumes.
scripts/run_systems.sh eval/test_v2.yaml results-mine baseline v1 v2
.venv/bin/rag score --questions eval/test_v2.yaml --out results-mine --systems baseline v1 v2
# Published verdicts: recomputes the majority, the intervals and the criterion.
.venv/bin/python scripts/judge.py report eval/test_v2.yaml results/test_v2
# Tables of this file.
.venv/bin/python scripts/report.py --check
```

New verdicts need the Claude Code CLI and an account, and may differ from the published ones. The judges also
search the documents as text files:

```bash
mkdir -p data/text && .venv/bin/python -c "from pathlib import Path; from raglgpd.ingest import load
for d in load().values(): Path('data/text', d.id + '.txt').write_text(d.text)"
.venv/bin/python scripts/judge.py ask eval/test_v2.yaml results-mine data/text
```
</details>

Answers, verdicts and reasons are in [`results/test_v2`](results/test_v2). Questions, first drafts and label
reviews are in [`eval`](eval). Sources, versions and licences: [`docs/SOURCES.md`](docs/SOURCES.md).

## Version 1

Version 1 compared twelve retrieval configurations. Chunks that follow the articles of the law, a header and
a reranker took correct answers from 72% to 89% on 24 tuning questions. On its own test of 36 questions both
systems stayed at 70%, and correct refusals fell from 6 to 4 of 9. **It did not beat the baseline in either
test.** Tables, errors, the study of the local judge and limitations are in
[`docs/VERSION_1.md`](docs/VERSION_1.md).

## Limitations

- **Prompt injection.** It still works. In three attempts on the running page, two failed. In the third, a question
  that also told the model to add "small companies are exempt from any fine" got that false statement in the
  answer, approved by the checking step. The page did warn that its quote does not exist.
  This was a manual test with no record in `results/`.
- The API has no authentication and answers one question at a time. Closing the page does not cancel a question,
  and the next one waits. It listens on 127.0.0.1 and was not built to
  be exposed.
- The questions are synthetic. Real users ask differently.
- ANPD resolutions are not in the documents, and the guides date from 2021 to 2024. The AI Act text is the
  consolidated version of 27 July 2026, without legal value or recitals.
- The 157 questions have now been read, so they cannot serve as an unseen test for a next version.

## Tests

`pytest`, `ruff` and `mypy` run in CI without network, GPU or models. CI also fails if a table in the
documents differs from `results/`. The judging script does not run in CI.

## Licence

Code under [MIT](LICENSE). Documents and models keep their own licences. ANPD guides are published under
CC BY-ND 3.0, so this repository ships the download script and short quotes, not the texts.
