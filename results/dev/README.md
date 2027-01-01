# How version 2 was chosen

These are development results, on the 60 questions already used in version 1 (45 answerable, 15
not). They were used to choose the system, so they are not a test of it. The test uses other
questions, which were not opened while version 2 was being built.

"Handled" means every expected fact is in the answer, or a refusal when the documents hold no
answer. It is computed by pattern matching, with no human review.

<!-- table -->
| System | Compared with | Handled | Correct answers | Correct refusals | Wrong refusals | Evidence in context | Δ handled (95% CI) | Gained / lost | p50 s |
|---|---|---|---|---|---|---|---|---|---|
| baseline | – | 43/60 | 31/45 | 12/15 | 5/45 | 0.77 | – | – | 4.3 |
| v1 | baseline | 45/60 | 35/45 | 10/15 | 2/45 | 0.93 | +3 pp (-8 to +15) | 7 / 5 | 4.4 |
| v2 | v1 | 57/60 | 42/45 | 15/15 | 0/45 | 0.94 | +20 pp (+7 to +33) | 15 / 3 | 23.1 |
| v1+corpus | v1 | 47/60 | 35/45 | 12/15 | 2/45 | 0.93 | +3 pp (+0 to +8) | 2 / 0 | 4.5 |
| v1+split | v1 | 47/60 | 37/45 | 10/15 | 1/45 | 0.94 | +3 pp (+0 to +8) | 2 / 0 | 4.5 |
| v1+filter | v1 | 46/60 | 36/45 | 10/15 | 1/45 | 0.94 | +2 pp (-3 to +7) | 2 / 1 | 4.6 |
| v1+no-rerank | v1 | 44/60 | 33/45 | 11/15 | 4/45 | 0.87 | -2 pp (-10 to +7) | 3 / 4 | 4.4 |
| v1+budget | v1 | 45/60 | 34/45 | 11/15 | 2/45 | 0.94 | +0 pp (-8 to +8) | 3 / 3 | 5.1 |
| v1+flexible | v1 | 47/60 | 37/45 | 10/15 | 1/45 | 0.93 | +3 pp (-3 to +10) | 3 / 1 | 5.1 |
| v1+check | v1 | 47/60 | 35/45 | 12/15 | 2/45 | 0.93 | +3 pp (+0 to +8) | 2 / 0 | 7.9 |
| v1+qwen3.5 | v1 | 53/60 | 39/45 | 14/15 | 3/45 | 0.93 | +13 pp (+3 to +25) | 10 / 2 | 4.6 |
| v1+gemma4 | v1 | 52/60 | 39/45 | 13/15 | 1/45 | 0.93 | +12 pp (+0 to +23) | 11 / 4 | 6.0 |
| v1+ministral | v1 | 49/60 | 35/45 | 14/15 | 5/45 | 0.93 | +7 pp (-5 to +18) | 9 / 5 | 8.1 |
| combined | v1 | 53/60 | 40/45 | 13/15 | 1/45 | 0.94 | +13 pp (+3 to +23) | 9 / 1 | 9.0 |
| combined+gemma4 | combined | 57/60 | 42/45 | 15/15 | 0/45 | 0.94 | +7 pp (-3 to +17) | 7 / 3 | 11.9 |
| combined+qwen3.5 | combined | 57/60 | 42/45 | 15/15 | 1/45 | 0.94 | +7 pp (-3 to +17) | 7 / 3 | 9.5 |
| combined+ministral | combined | 53/60 | 38/45 | 15/15 | 5/45 | 0.94 | +0 pp (-12 to +12) | 6 / 6 | 16.7 |
| v2-no-rerank | v2 | 53/60 | 38/45 | 15/15 | 3/45 | 0.87 | -7 pp (-15 to +0) | 1 / 5 | 10.6 |

Best system on all questions: 95.0% handled. Chosen on four fifths and measured on the rest (5 folds, 200 rounds): 92.6%.
<!-- /table -->

Δ and its interval come from a paired bootstrap over the questions. Every single-change interval
is wide at this sample size, so a change was kept for a clear reason plus a result that did not
contradict it, not for the score alone.

Times: except for `v2`, every row that uses the reranker reuses its saved scores, so it leaves out the slowest step. `v2`
was timed without any cache. See "Real time per question" below.

## What was kept

| Change | Error of version 1 it addresses | Effect alone |
|---|---|---|
| Corpus without credits, contents and empty pages | Passages with no content took space in the prompt | 2 gained, 0 lost |
| Search each law separately when a question names both | In comparisons one law crowded out the other | 2 gained, 0 lost |
| Up to 8 statements instead of 3, with a prompt that asks for every item | Lists were cut short | 3 gained, 1 lost |
| Second look by the same model, which can only remove statements or refuse | Answers to questions the documents do not cover | 2 gained, 0 lost |
| Gemma 4 12B instead of Qwen3 8B | Wrong reading of passages that had been found | 52 against 45 handled |

The reranker stays. Without it version 2 drops from 57 to 53 (5 lost, 1 gained), and it wrongly
refuses 3 questions instead of none. The interval reaches zero, so the evidence is modest, and the
cost is high: about half of the time per question.

## What did not help

- A larger budget (1800 words instead of 1200): 3 gained, 3 lost.
- Limiting the search to the only law a question names (`filter`): it adds one more rule than
  `split`, scored one lower and lost a question that version 1 answered.
- Ministral 3 14B: the slowest generator, with 5 wrong refusals in the combined system.
- Qwen3.5 9B ties with Gemma 4 at 57 and is about 2.4 s faster. Gemma was preferred because it had
  no wrong refusal, against one. This difference is a single question and proves nothing.

## What is left

An AI model (Claude) read the 45 answerable answers of the two finalists; no person did. Of the
three questions `v2` misses in the table, it judged q01 a real omission (the 2% cap) and q25 and
q38 correct answers that the pattern did not recognise. It also found that q36, counted as
correct, leaves out the part about registration. The patterns were not changed to fit.

## Real time per question

`results/rehearsal/` holds a full run with the command below and no cache, on an RTX 3060 with
embeddings and reranker on 6 CPU threads. All 180 answers were identical to the development run.

| System | p50 | p95 |
|---|---|---|
| baseline | 4.3 s | 5.9 s |
| v1 | 16.1 s | 20.3 s |
| v2 | 23.1 s | 36.7 s |

## Running the three systems on a questions file

```bash
OMP_NUM_THREADS=6 scripts/run_systems.sh QUESTIONS.yaml OUTPUT_DIR baseline v1 v2
.venv/bin/rag score --questions QUESTIONS.yaml --out OUTPUT_DIR --systems baseline v1 v2
```

Repeating the first command resumes where it stopped. The runner reads only the id and the text of
each question; expected answers are read by the second command.
