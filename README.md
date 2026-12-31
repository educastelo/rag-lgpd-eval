# rag-lgpd-eval

[Português](README.pt-BR.md)

Question answering over Brazilian data protection law (LGPD), five guides from the Brazilian
authority (ANPD) and the EU AI Act, in Portuguese. Every statement must cite a passage, and the
system must refuse when the documents have no answer. Everything runs locally with open models.

The point of the repository is the measurement: what each retrieval change was worth, how often the
answers are wrong, and what the wrong ones look like.

![A question answered with citations](docs/screenshot.png)

> Demonstration project. It is not legal advice and it makes mistakes, some of them listed below.

## Main result

Configurations were chosen on 24 tuning questions and measured once on 36 others.

- On the tuning questions, chunks that follow the articles of the law, plus a header and a reranker,
  took recall from 0.64 to 1.00 and correct answers from 72% to 89%.
- **On the test questions, that gain did not hold.** Recall went from 0.85 to 0.89, and correct answers
  stayed at 70% in both systems. Correct refusals went from 6 of 9 to 4 of 9.
- With 27 answerable and 9 unanswerable test questions, the intervals are wide. The test does not
  show that the selected system is better than the baseline, or that it is worse.
- The same chunks *without* the reranker had the best test recall (0.94). The choice was already
  made, so it was not changed after seeing the test.

## Architecture

```mermaid
flowchart LR
  subgraph Index
    D[Official sites] -->|download, hash| P[Parser] --> C[Chunks: article, annex or page] --> E[bge-m3] --> Q[(Qdrant)]
  end
  subgraph Answer
    U[Question] --> S[Top 30 by vector] --> R[bge-reranker-v2-m3] --> B[First 1,200 words]
    B --> L[Qwen3-8B, JSON grammar] --> V[Quote checked against source] --> A[Answer or refusal]
  end
  Q --> S
```

The LLM can only emit JSON with statements, a source number and a copied quote. Code, not a model,
checks that each quote exists in the cited passage; the page flags the ones that do not.

Qwen3-8B (Q4_K_M) was chosen because it is Apache-2.0, handles Portuguese and leaves room under an
8 GB VRAM limit. No other generator was compared.

## Run

```bash
docker compose up
```

Then open http://localhost:8000. The first start downloads about 10 GB (LLM, two retrieval models)
and the documents, and builds the index. It runs on CPU. The
memory limits in `compose.yaml` add up to 15 GB. Set `PORT` if 8000 is taken.

With an NVIDIA GPU and the NVIDIA Container Toolkit:
`docker compose -f compose.yaml -f compose.gpu.yaml up`. **That file has only been validated for
syntax**: the development machine has no Container Toolkit. The GPU numbers here come from
`scripts/llm.sh`, which runs the same image with the host driver mounted.

<details><summary>Reproduce the evaluation</summary>

```bash
python3.12 -m venv .venv
.venv/bin/pip install torch --index-url https://download.pytorch.org/whl/cpu
.venv/bin/pip install -e ".[dev]"
.venv/bin/rag download && .venv/bin/rag ingest && .venv/bin/rag check
.venv/bin/python scripts/fetch_models.py
.venv/bin/rag eval-retrieval --split tune          # RAG_DEVICE=cuda with a CUDA build of torch
scripts/llm.sh models/Qwen3-8B-Q4_K_M.gguf .venv/bin/rag eval-answers --split tune --configs baseline structural+header+rerank
scripts/llm.sh models/granite-3.3-8b-instruct-Q4_K_M.gguf .venv/bin/rag judge --split test --configs baseline structural+header+rerank
.venv/bin/python scripts/report.py                  # rewrites the tables below from results/
```

The evaluation refuses to overwrite a finished test result. Delete the file to reproduce it.
</details>

## Data

60 questions: 45 with an answer (7 need two passages, usually from two documents) and 15 without.
Each answer points to literal quotes, and `rag check` verifies that they exist in the documents. A
chunk counts as relevant when it overlaps those quotes, so the labels do not depend on how the text
was split.

**The questions, expected answers and labels were written with AI. The quotes were checked by a
script. Human review is pending** ([`eval/review.csv`](eval/review.csv) is the sheet for it).

Sources, versions and licences: [`docs/SOURCES.md`](docs/SOURCES.md).

## Retrieval

`recall@1200w` is the share of the expected evidence inside the 1,200 words sent to the LLM. It is
the main metric because recall@5 favours large chunks. Each row changes one thing relative to the row
named in "Compared with". Intervals are paired bootstrap, 95%.

**Test, 27 questions, run once:**

<!-- retrieval-test -->
| Configuration | recall@1200w | recall@5 | MRR | nDCG@10 | Compared with | Δ recall in context (95% CI) |
|---|---|---|---|---|---|---|
| baseline | 0.85 | 0.78 | 0.58 | 0.63 | – | – |
| size-100 | 0.83 | 0.70 | 0.54 | 0.58 | baseline | -0.02 (-0.13 to +0.09) |
| size-400 | 0.59 | 0.70 | 0.55 | 0.61 | baseline | -0.26 (-0.43 to -0.11) |
| structural | 0.83 | 0.81 | 0.62 | 0.67 | baseline | -0.02 (-0.15 to +0.11) |
| structural+header | 0.94 | 0.87 | 0.72 | 0.76 | structural | +0.11 (+0.00 to +0.22) |
| bm25-only | 0.63 | 0.59 | 0.43 | 0.48 | baseline | -0.22 (-0.41 to -0.04) |
| hybrid | 0.78 | 0.76 | 0.61 | 0.64 | baseline | -0.07 (-0.19 to +0.00) |
| rerank | 0.89 | 0.85 | 0.72 | 0.76 | baseline | +0.04 (-0.04 to +0.13) |
| hybrid+rerank | 0.83 | 0.80 | 0.70 | 0.74 | hybrid | +0.06 (-0.04 to +0.19) |
| structural+header+hybrid | 0.81 | 0.78 | 0.71 | 0.74 | structural+header | -0.13 (-0.26 to -0.02) |
| structural+header+rerank | 0.89 | 0.87 | 0.81 | 0.81 | structural+header | -0.06 (-0.15 to +0.00) |
| all | 0.87 | 0.87 | 0.80 | 0.81 | structural+header+hybrid | +0.06 (-0.04 to +0.19) |
<!-- /retrieval-test -->

What held on both splits: adding the document and article to the chunk helped; keyword search
(BM25) alone was worse; 400-word chunks were worse within the same word budget. Hybrid search helped
on tuning and hurt on test, so it should not be trusted either way at this sample size.

<details><summary>Tuning, 18 questions (used to choose)</summary>

<!-- retrieval-tune -->
| Configuration | recall@1200w | recall@5 | MRR | nDCG@10 | Compared with | Δ recall in context (95% CI) |
|---|---|---|---|---|---|---|
| baseline | 0.64 | 0.64 | 0.56 | 0.56 | – | – |
| size-100 | 0.64 | 0.53 | 0.46 | 0.49 | baseline | +0.00 (-0.22 to +0.22) |
| size-400 | 0.53 | 0.64 | 0.46 | 0.50 | baseline | -0.11 (-0.33 to +0.11) |
| structural | 0.61 | 0.61 | 0.58 | 0.56 | baseline | -0.03 (-0.25 to +0.19) |
| structural+header | 0.75 | 0.75 | 0.68 | 0.67 | structural | +0.14 (+0.00 to +0.31) |
| bm25-only | 0.58 | 0.53 | 0.50 | 0.50 | baseline | -0.06 (-0.33 to +0.22) |
| hybrid | 0.72 | 0.72 | 0.54 | 0.56 | baseline | +0.08 (+0.00 to +0.22) |
| rerank | 0.81 | 0.81 | 0.70 | 0.72 | baseline | +0.17 (+0.00 to +0.33) |
| hybrid+rerank | 0.86 | 0.83 | 0.71 | 0.73 | hybrid | +0.14 (+0.00 to +0.31) |
| structural+header+hybrid | 0.78 | 0.69 | 0.61 | 0.65 | structural+header | +0.03 (-0.14 to +0.19) |
| structural+header+rerank | 1.00 | 0.97 | 0.97 | 0.97 | structural+header | +0.25 (+0.06 to +0.44) |
| all | 0.92 | 0.92 | 0.92 | 0.91 | structural+header+hybrid | +0.14 (-0.03 to +0.33) |
<!-- /retrieval-tune -->

</details>

## Answers

**Test, 36 questions, run once:**

<!-- answers-test -->
| Metric | baseline | structural+header+rerank | Paired difference |
|---|---|---|---|
| Answer contains all expected facts | 70% (52–85, n=27) | 70% (52–85, n=27) | +0 pp (-15, +15; n=27) |
| Wrong refusal (answer existed) | 7% (0–19, n=27) | 7% (0–19, n=27) | +0 pp (-11, +11; n=27) |
| Correct refusal (no answer in corpus) | 67% (33–100, n=9) | 44% (11–78, n=9) | -22 pp (-56, +0; n=9) |
| Evidence reached the LLM | 85% (74–94, n=27) | 89% (78–96, n=27) | +4 pp (-7, +15; n=27) |
| Citations pointing at the expected passage | 73% (59–86, n=25) | 69% (55–81, n=25) | -2 pp (-16, +13; n=24) |
| Expected evidence that was cited | 82% (68–94, n=25) | 88% (76–98, n=25) | +8 pp (+0, +21; n=24) |
| Quotes that exist literally in the source | 92% (85–98, n=28) | 95% (90–100, n=30) | +3 pp (-6, +11; n=27) |
| Answers whose numbers all appear in the cited source | 100% (100–100, n=28) | 100% (100–100, n=30) | +0 pp (+0, +0; n=27) |
| Statements supported, according to the LLM judge | 79% (68–89, n=53) | 84% (73–93, n=56) | – |
| Generation time p50 / p95 | 4.2 s / 5.7 s | 4.3 s / 6.3 s | – |
<!-- /answers-test -->

"Contains all expected facts" is a strict pattern match written before the test. Generation times
are for the LLM on an RTX 3060.

A literal quote is not a correct answer. Quotes were almost always real, and the answer still failed
in 30% of the cases.

### The judge

A second model from another family (Granite 3.3 8B) checks whether each statement follows from its
passage. It was tested first on pairs built from tuning questions, whose label is known:

<!-- judge -->
| Judge test pairs | Judge was right |
|---|---|
| True statement, right passage | 80% (60–100, n=15) |
| One fact altered | 54% (31–77, n=13) |
| Passage from another question | 100% (100–100, n=15) |
<!-- /judge -->

The judge recognises an unrelated passage, but it misses about half of the statements with one altered
fact, close to a coin toss. **Its score is therefore not evidence that the answers are faithful**, and no
decision here used it. In the errors below it caught the first and approved the second.

## Three real errors from the test

**1. Right quote, wrong law (q58).** *What is the limitation period to claim compensation in court for
a data leak?* The documents do not say. The system answered "five years", quoting the AI Act
article 75-C, which limits the powers of the EU AI Office. The quote is literal, so the automatic
check passed. This is the most dangerous kind of error here: it looks verified. The prompt asks for
refusal, but nothing checks that the passage is about the same subject.

**2. Rule turned upside down (q09).** *When may a company keep personal data after processing ends?* The
system said that data may be kept when the purpose has been achieved. Article 15 of the LGPD lists
that as a reason for processing to *end*. The right passage, article 16, was ranked first and also
cited; the model joined the two and left out three of the four legal exceptions.

**3. Comparison with half the evidence (q39).** *Compare the maximum fine in the LGPD and in the AI
Act.* All the passages in the context came from the AI Act, because a single search ranks everything
against one mixed question. The system refused, which is better than inventing, but the answer exists.
Splitting comparisons into one search per document is the obvious next step. It was not tested.

### Errors of the evaluation itself

Found while reading the test answers. The scores above were **not** corrected for them.

- q28 and q21: the answers look right (a self-employed doctor can be a controller; credit scoring is
  high-risk) but miss a word that the pattern requires.
- q47 and q53: the system said that the documents do not specify the answer, in the form of a cited
  answer. It counts as a failed refusal.
- q55 asks who heads the ANPD *today*. It was labelled unanswerable, but the credits page of a 2022
  guide has a name, and the system presented it as current. The label's reason is wrong; the answer
  is still unsafe.

## Latency

One question at a time, on the running application, with tuning questions.

<!-- latency -->
| Seconds, p50 / p95 | Ryzen 7 5800X, 6 threads, LLM on CPU (n=10) | Ryzen 7 5800X, 6 threads, LLM on RTX 3060 (n=18) |
|---|---|---|
| Retrieval and reranking | 27.6 / 45.3 | 12.0 / 15.9 |
| Generation | 122.8 / 174.7 | 4.8 / 6.8 |
| Total | 152.1 / 203.6 | 17.0 / 20.8 |
<!-- /latency -->

The CPU column is the `docker compose up` stack, on a shared machine that was short of memory, so read
it as an upper range; with 10 questions its p95 is close to the slowest one. On CPU this is usable for a
demonstration, not for a person waiting. Retrieval runs on CPU in both columns, and most of it is the
reranker, whose benefit the test did not confirm. To turn it off:
`RETRIEVAL=structural+header docker compose up`.

## Limitations

- Small sample, written with AI, without human review. Real users ask differently.
- One generator and one prompt family. A first prompt was replaced during tuning; its results are in
  `results/prompt1`.
- The AI Act text is the consolidated version of 27 July 2026. It has no legal value and no recitals.
- The ANPD guides date from 2021 to 2024 and may predate later rules. ANPD resolutions are not in
  the documents.
- Citation precision counts any passage other than the labelled one as wrong, even when it also
  supports the statement.

## Tests

`pytest`, `ruff` and `mypy` run in CI without network, GPU or models. CI also fails if a table in this
file differs from `results/`.

## Licence

Code under [MIT](LICENSE). Documents and models keep their own licences. ANPD guides are published
under CC BY-ND 3.0, so this repository ships the download script and short quotes, not the texts.
