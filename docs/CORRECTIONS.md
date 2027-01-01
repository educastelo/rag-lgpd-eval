# Corrections after the first review

An independent review, also made by AI, found errors in the evaluation, in the text and in the API.
The test was **not** run again: prompt, retrieval, corpus and saved answers are the same. Metrics were
recomputed from the saved answers. The previous files are in `results/round1`.

| What was wrong | What changed | Effect |
|---|---|---|
| The judge did not see the question or the name of the source, and some "altered" statements were still true | New pairs written as full sentences, new judge prompt, passages checked not to hold the evidence | Its measured accuracy rose. The old 54% was wrong |
| Judge intervals treated statements of one answer as independent | Bootstrap over questions | Intervals changed |
| Expected answer of q07 (tuning) ignored ANPD Statement 1/2023 | Corrected, with a second piece of evidence | Some tuning numbers changed; the selected configuration is still the best and correct answers did not change |
| The quote check accepted one-word quotes, a cut that drops a "não", and pieces out of order; it rejected "5º" against "5.º" | Fixed | None on the saved answers |
| The number check accepted "50" when the source had 50,000,000 | Scales are compared as numbers | None on the saved answers |
| Patterns for "2%" and "7%" also accepted "12%" and "17%" | Word boundary added | None on the saved answers |

Test patterns were not changed to improve a score. Answers that the pattern judges wrongly, in both
directions, are listed in [the page of version 1](VERSION_1.md#errors-of-the-evaluation-itself).

<!-- corrections -->
| Result | Before | After |
|---|---|---|
| Judge right, true pairs | 80% (60–100, n=15) | 100% (100–100, n=14) |
| Judge right, altered pairs | 54% (31–77, n=13) | 86% (75–96, n=14) |
| Judge right, other pairs | 100% (100–100, n=15) | 86% (64–100, n=14) |
| Judge, test, baseline, statements_supported | 79% (68–89, n=53) | 83% (71–93, n=28) |
| Judge, test, baseline, answers_fully_supported | 68% (50–82, n=28) | 71% (54–86, n=28) |
| Judge, test, structural+header+rerank, statements_supported | 84% (73–93, n=56) | 79% (67–89, n=30) |
| Judge, test, structural+header+rerank, answers_fully_supported | 70% (53–87, n=30) | 63% (47–80, n=30) |
| Answers, tune, baseline, citation_precision | 57% (37–77, n=15) | 60% (40–80, n=15) |
| Answers, tune, structural+header+rerank, citation_recall | 97% (92–100, n=18) | 94% (86–100, n=18) |
| Answers, test, all metrics | no change | no change |
| Retrieval, tune, size-100, recall@5 | 0.528 | 0.500 |
| Retrieval, tune, size-100, ndcg@10 | 0.490 | 0.480 |
| Retrieval, tune, size-400, recall@budget | 0.528 | 0.500 |
| Retrieval, tune, size-400, recall@5 | 0.639 | 0.611 |
| Retrieval, tune, size-400, ndcg@10 | 0.498 | 0.476 |
| Retrieval, tune, structural+header, ndcg@10 | 0.666 | 0.661 |
| Retrieval, tune, bm25-only, recall@budget | 0.583 | 0.556 |
| Retrieval, tune, bm25-only, ndcg@10 | 0.501 | 0.493 |
| Retrieval, tune, hybrid, recall@5 | 0.722 | 0.694 |
| Retrieval, tune, hybrid, ndcg@10 | 0.559 | 0.550 |
| Retrieval, tune, rerank, ndcg@10 | 0.720 | 0.711 |
| Retrieval, tune, hybrid+rerank, ndcg@10 | 0.734 | 0.726 |
| Retrieval, tune, structural+header+hybrid, ndcg@10 | 0.648 | 0.642 |
| Retrieval, tune, structural+header+rerank, ndcg@10 | 0.969 | 0.961 |
| Retrieval, tune, all, ndcg@10 | 0.913 | 0.905 |
<!-- /corrections -->
