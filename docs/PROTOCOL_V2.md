# Version 2: protocol, written before the test

Version 1 was tuned on 24 questions and tested once on 36. The gain seen in tuning did not hold: correct
answers stayed at 70% and correct refusals fell from 6 to 4 of 9. Version 2 addresses the causes found in
that error analysis and is measured on new questions.

## Data

- **Development:** all 60 questions of version 1. Its test set is no longer a test set: the errors were read.
- **New test:** about 150 questions, about 100 answerable (at least 25 needing two passages) and about 50
  unanswerable. Most of the unanswerable ones are close to the topic of the documents.
- The new questions are written by a model from a different family than the one that builds the system, from
  the source documents only. The builder does not see them.
- Three Claude models review every label before the test. A question is corrected or dropped when the
  majority rejects it. No label changes after the systems have run.
- The SHA-256 of the test file, the code and the configurations are committed and pushed before the run.

## Systems

1. `baseline`: version 1 baseline.
2. `v1`: the configuration selected in version 1.
3. `v2`: one configuration, chosen on development data only.

All three run once on the new test. A run that stops for a technical reason may be resumed, not restarted,
and this is reported.

## Scoring

Each answer gets one verdict: **handled correctly** or not.

- Answerable: every required fact is present and nothing stated contradicts the sources.
- Unanswerable: the system refuses, or says that the documents do not contain the answer, and does not
  assert an answer.

Three Claude models judge each answer against the label and the passages, without knowing which system wrote
it, in shuffled order. The majority decides. The automatic score of version 1 is reported next to it.

## What counts as an improvement

- **Primary comparison:** share of questions handled correctly, `v2` minus `baseline`.
- Version 2 is an improvement only if the 95% paired bootstrap interval of that difference is above zero
  **and** neither correct answers nor correct refusals fall by more than 5 points.
- `v2` minus `v1`, answers alone, refusals alone, retrieval and latency are secondary.
- The result is published whether or not the criterion is met.

## Known limits

Questions, labels and verdicts are produced by AI, with no expert review. The reviewers and judges are from
one company, the same as the model that builds the system.

## Changes made before the test

Recorded before any system answered a new question. The systems, scoring and criterion did not change.

- **Two authors instead of one.** Gemini 4 wrote the first 75 questions, all answerable from one passage, and
  then reached its usage limit. Kimi K3.1 Pro writes the rest: the questions that need two passages and the
  unanswerable ones. Question type and author are therefore tied, so a difference between types may partly be
  a difference between authors.
- **Shared origin.** Version 2 was frozen with Gemma 4 as its language model. Gemma and Gemini both come from
  Google, which could favour version 2 on those 75 questions. Results are also reported by author.

## Frozen before the run

- **Test file:** 157 questions, 105 answerable (33 needing two passages) and 52 unanswerable. SHA-256
  `1c72cd6f433a83a52a0886efe5f830aff92f0a7d409750a43218a8861f01bd93`. The file is published with the results.
- **Label review:** Fable 5.2, Opus 5.6 and Sonnet 5.6 reviewed all 165 drafts. The majority rejected 16:
  8 were dropped and 8 corrected. Two more were corrected after a single vote, because a required fact was
  not asked for and because a question mentioned "the corpus".
- **System code and configurations:** commit `641f52f`. Later commits change only results, documents and
  the judging script.
- **Judging:** `scripts/judge.py`, committed with this text. Judges can also search the source documents.
- **A clarification.** Some unanswerable questions ask whether a rule requires something it never mentions.
  Saying that the documents do not require it counts as handled correctly. The automatic score only accepts a
  refusal there, so it is stricter.
- **Independence.** The agent that coordinates the project corrected the labels and wrote the judging script.
  It had seen the development results, but no answer to a new question.

## Changes made after the run

- **Commit identifiers.** On 2027-01-01 the commit messages of this repository were edited to remove
  co-author lines, which changed every commit identifier. Files, dates and order of the commits are the same.
  The identifier above was updated; it was `1f7938c` when the test ran.
