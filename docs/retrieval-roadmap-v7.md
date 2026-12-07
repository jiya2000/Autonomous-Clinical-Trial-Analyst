# Controlled precision work — v7 evaluation tooling

This is an evaluation/experiment update, not a new production retrieval profile. The v6 application continues to use the preserved v3 index, existing cached models and 60 candidates. No cloud uploads, model downloads or test-query retrieval were performed for this update.

## Completed first steps

1. Added fixed-denominator P@1, P@3 and P@5, strict variants, returned precision, fill rate and hit indicators to versioned evaluation tooling.
2. Derived the extra cutoffs from the unchanged historical frozen fresh rankings, without retrieving or tuning on that set.
3. Ran one development-only factor comparison: 60 versus 100 candidates, with the same cached embedding/reranker models, fusion, filtering and top-five output. The ordered top-five lists were identical between arms. Retain 60; do not claim a quality improvement from increasing this setting.
4. Prepared independently shuffled, rank/score/config-hidden review sheets for the pooled development passages. Grades/rationales are blank. No independent reviewer labels or scores have been invented.
5. Prepared a **draft** 150-question work pack across 30 trials outside previous labeled evaluations: 50 development questions across 10 trials and 100 test questions across 20 different trials. Questions are template proposals, not yet source-authored/reference-verified or independently reviewed. No new test questions were retrieved.
6. Added label completeness, trial separation and freeze gates, raw reviewer agreement, quadratic weighted kappa and separate adjudication support. Frozen output refuses overwrite.

The engineering checks pass **155 backend tests**, including nine new metric/review regressions. Historical reports, baseline indexes and the cloud ledger remain unchanged. The new code is under `backend/evaluation/retrieval_v7.py`, `review_v7.py` and `backend/tests/test_retrieval_v7.py`.

## What can be reported now

[Cutoff report](precision-cutoffs-v7.json): historical v3 fresh rankings, 12 questions across four trial-scoped studies; AI-reviewed labels, not independent clinical validation.

| Cutoff | Precision | Strict precision |
| --- | ---: | ---: |
| P@1 | 100.00% | 100.00% |
| P@3 | 75.00% | 63.89% |
| P@5 | 56.67% | 48.33% |

These newly calculated cutoffs describe the same old rankings, not a v7 quality gain. P@1 on 12 queries does not establish general answer accuracy. The production precision claim remains unchanged; 95% P@5 is unsupported.

Missing slots remain misses for fixed P@k. For example, one relevant result plus four irrelevant results gives P@5 = 1/5. Dropping the four irrelevant results still gives P@5 = 1/5; returned precision changes from 1/5 to 1/1 while fill rate falls. Threshold experiments must therefore report fixed P@k, returned precision, coverage, recall/abstention tradeoffs and latency separately. Do not inflate P@5 by changing its denominator.

A narrow question can have fewer than five genuinely relevant passages, but an incomplete judgment pool cannot establish the true corpus-wide relevance ceiling. P@1/P@3 and independent answer quality help interpret the result without redefining the metric.

## Development experiment and review files

[Experiment decision](candidate-experiment-v7.json) records the unchanged rankings and no production promotion. Raw outputs are local:

```text
data/retrieval-v7/rankings.json
data/retrieval-v7/reviewer-a.csv
data/retrieval-v7/reviewer-b.csv
data/benchmark-v7/questions-draft.json
```

The experiment used three rounds with result caching disabled. Only the first query/scoped index was explicitly warmed, so no controlled latency advantage is claimed. The blinded review pool has no rank, model score, configuration or prior grade columns. Text exported to new sheets is escaped against spreadsheet formula interpretation. Existing generated sheets contain source passages beginning with page labels; do not add score/config columns when sharing for review.

Commands, from `backend`:

```sh
.venv/bin/python -m evaluation.retrieval_v7 recorded
.venv/bin/python -m evaluation.review_v7 agreement --left <reviewer-a.csv> --right <reviewer-b.csv>
.venv/bin/python -m evaluation.retrieval_v7 score --left <reviewer-a.csv> --right <reviewer-b.csv> --adjudicated <disagreements.csv>
```

Reviewer CSV columns include `pair_id`, `grade` and `rationale`. Valid grades are 0 (irrelevant/conflicting/wrong scope), 1 (correct partial support) and 2 (direct substantial support), with an original-PDF rationale. Both independent reviewers must label the full same pool. Omit `--adjudicated` when they agree; otherwise the separate adjudication file must contain exactly the disputed pair IDs. Preserve raw reviewer files: agreement is calculated before adjudication, rather than editing both sheets to make agreement look perfect.

Development quality scores stay under `data/` and must not be described as final test results. A peer review of existing development passages is useful but does not independently validate the historical fresh-test labels. Reviewer identity/independence is a declared human-review process, not authenticated by a string ID in a file.

## New benchmark freeze requirements

The draft pack is **not frozen or scored**. For each proposed question:

- Read the original protocol, resolve ambiguity and edit the question before freezing.
- Record an answer/reference or the justified expectation of abstention. Confirm negative candidates instead of automatically labeling requests for final outcomes unanswerable.
- For answerable questions, supply source SHA-256, physical page and exact reference quote. The freeze command checks that the reference belongs to the same NCT and occurs on the pinned original page.
- Obtain two distinct independent human review IDs, set `reviewer_type` to `independent_human`, and retain the rationale/status declaration.
- Confirm at least five development and ten test hard negatives/unanswerables. Fill `expected_answerable` as a Boolean, never infer it from a retrieval miss.

`review_v7 freeze` refuses draft/incomplete records, overlapping trial splits, insufficient sizes, missing independent-review metadata, missing references, wrong-trial evidence and overwritten frozen output. It writes a SHA-256 freeze marker. Questions and labels must not be edited after inspecting test rankings; future changes need a new version.

Use the new development split for subsequent tuning; freeze the final model/settings/threshold choice before one separate test evaluation. The proposed test set contains 100 questions across 20 trials, but it does **not** yet establish a 100-question benchmark result. The underlying source corpus is diabetes-focused; more trials alone do not establish coverage across every clinical specialty.

## Next experiments, one factor at a time

| Phase | Controlled experiment | Required gate |
| --- | --- | --- |
| Stronger reranker | Keep embedding/index/candidate count fixed; test a pinned BGE or MedCPT cross-encoder revision against the current reranker | New model download/local resource check; blinded judgments for new results; quality/coverage/latency comparison |
| Candidate/score threshold | Tune on development only; distinguish raw logits from calibrated probabilities | Report fixed P@k plus returned precision/fill/recall; no threshold copied across models |
| Embeddings | Create a separate versioned collection with the new model dimension and correct query/document encoding | Current schema is 384-dimensional; model name substitution alone is unsafe. MedCPT query/article encoders are a paired design |
| Query handling | Add protocol vocabulary, then compare multi-query fusion or soft section boosts separately | Preserve query facts/numeric constraints; “age” must not invent “18–65” or another answer bound |
| Chunking | Diagnose v4/v4b minimum-age/ABI regressions; compare boundary/header/table/list behavior on a larger development corpus | Preserve original-page spans; keep baseline copies; no promotion from a small cherry-picked example |
| Noise | Evaluate header/footer/TOC/boilerplate signals individually | Do not blanket-delete appendices/safety material that may contain the requested fact |
| Hybrid fusion | Tune weights or RRF constant separately; then exact-term boosts | Fix all other settings; protect numeric/operator fidelity and recall |
| LLM relevance filter | Grade candidates after reranking using local resources | Measure wrong rejection, useful-answer coverage, recall and extra latency. Same-model self-grading is not independent relevance truth |
| Final evaluation | Freeze selected system, then evaluate independently labeled test questions once | Publish test metrics with sample sizes, annotation agreement and limitations |

Official model starting points: [BGE reranker](https://huggingface.co/BAAI/bge-reranker-v2-m3), [MedCPT cross-encoder](https://huggingface.co/ncbi/MedCPT-Cross-Encoder), [MedCPT query encoder](https://huggingface.co/ncbi/MedCPT-Query-Encoder). A biomedical name or larger model does not guarantee a gain on these protocols. Check intended inputs, license, revision, maximum sequence length, memory and inference cost before a swap. Fine-tuning remains a later option after sufficient clean training pairs exist; do not train on evaluation pairs.

## Current stopping point

The metric additions, controlled cached-model experiment, blinded review tooling and draft benchmark pack are complete. Stronger models, embeddings, query rewrites, new chunking, hybrid-weight tuning and the LLM relevance filter have **not** been applied to production. Independent labels and source review remain necessary before freezing the new test benchmark or claiming an improved precision/accuracy result. No new final evaluation number beyond the historical cutoff calculations is reported.
