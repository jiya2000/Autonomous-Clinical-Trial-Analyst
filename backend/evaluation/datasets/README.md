# Clinical trial passage relevance dataset v1

This is a **starter research evaluation** of passage retrieval for clinical
protocol questions. It is not a clinical decision benchmark or a validation of
medical advice. Reference facts were checked against original PDFs; labels were
reviewed by Codex (AI), without independent human or clinician review.

## Contents

- `clinical-trial-passages-v1.json`: 24 answerable questions across eight trials,
  four missing-trial controls, original-PDF evidence, reference answers, and
  141 explicit question/passage judgments covering 123 distinct indexed chunks.
- `clinical-questions-frozen.json`: the frozen questions, reference answers,
  source PDF URLs and physical page citations. Its SHA-256 is pinned in the dataset.
- Development: four trials, 12 answerable questions, two missing-trial controls.
- Heldout: four different trials, 12 answerable questions, two missing-trial controls.
  No trial appears in both splits.

Questions cover inclusion/exclusion criteria, enrollment, intervention schedules,
doses, primary outcomes, measurement thresholds, follow-up and safety rules.
Questions explicitly name an NCT identifier. This evaluates ranking passages
**within a known trial**, not discovery across unknown trials.

## Annotation procedure

1. Select a cloud-parsed trial plus seven unique trials sampled with seed 2027
   from 15–90-page source PDFs. Keep the selected cohort fixed.
2. Read original PDF text and author questions/reference facts independently of
   retrieval scores. Locate supporting physical pages; verify PDF SHA-256 values.
3. Pool exact-evidence anchors and the fixed baseline retriever's top five.
   Shuffle candidates and hide ranks/scores during AI relevance review.
4. Assign explicit grades: **2** = direct/substantially complete answer,
   **1** = correct partial answer or useful protocol-specific restatement,
   **0** = no requested fact, wrong context, or contradiction.
5. Verify every cited quote against the original PDF page, every point ID against
   Qdrant, and every passage content fingerprint before benchmarking.

A formal-criteria question was clarified before the frozen version was saved:
the source includes a flowchart with stricter age-boundary wording than the
formal inclusion criteria. The question now explicitly asks for formal criteria.
The TWB-103 whole-study stopping-rule inequality was also visually checked in
physical page 7 of the original PDF because extracted text uses a private font glyph.

The retriever and its ranking parameters were **not changed** to obtain these
baseline scores. Heldout labels are visible in this repository for auditability;
do not tune on that split. A future independent evaluation should add fresh trials
and unscoped questions.

## Metrics

- Precision@5: fraction of five result slots with grade **1 or 2**, averaged only
  over the 24 answerable questions. Missing slots count as misses.
- Strict precision@5: same denominator, but counts only grade **2**.
- Hit@1 and hit@5: whether at least one grade 1/2 passage appears at the requested
  rank cutoff. A hit does not prove that the complete answer can be generated.
- MRR@5: reciprocal rank of the first grade 1/2 passage, or zero if absent.
- Missing-trial no-evidence rate: how often the four absent-trial controls return
  no passages. These are easy source-filter tests, not semantic abstention tests.

Judgments are **pooled**, not exhaustive across the whole corpus. If a new
retriever returns an unjudged passage, evaluation stops and requires review.
If a judged passage changes, evaluation stops rather than applying stale labels.
Do not equate an unjudged passage with a negative example. Multiple partially
relevant passages do not establish factual correctness of the generated answer.

## Reproduce without cloud requests

Run from `backend/` after restoring the pinned PDF corpus and indexed collection:

```bash
export QDRANT_PATH=../data/qdrant
export HF_HOME=../.cache/huggingface
export HF_HUB_OFFLINE=1
.venv/bin/python -m evaluation.validate_clinical_dataset
.venv/bin/python -m evaluation.benchmark retrieval \
  --dataset evaluation/datasets/clinical-trial-passages-v1.json --rounds 3 \
  --output ../docs/clinical-retrieval-benchmark.json
```

Run these sequentially: embedded Qdrant permits only one owning process.
The checks use local PDFs, stored vectors and cached embedding/reranking models.
No LlamaParse credits or LLM inference calls are required.

For a new annotation version, `evaluation.build_clinical_dataset` reconstructs
source snapshots and a shuffled candidate review pool under ignored `data/`.
It does not assign final labels. Explicitly review candidates and version the
final JSON; do not silently overwrite frozen questions or copy automated matches
as unquestioned gold labels.

## Initial baseline

| Metric | Development | Heldout | All answerable questions |
| --- | ---: | ---: | ---: |
| Precision@5 (grades 1–2) | 28.33% | 51.67% | 40.00% |
| Strict precision@5 (grade 2) | 26.67% | 31.67% | 29.17% |
| Hit@1 | 66.67% | 100.00% | 83.33% |
| Hit@5 | 83.33% | 100.00% | 91.67% |
| MRR@5 | 0.750 | 1.000 | 0.875 |

All four missing-trial controls returned no evidence. With only 12 answerable
heldout questions and AI-reviewed labels, 100% heldout hit@1 is not a general
clinical accuracy claim. The 95% precision@5 target is not met.

A title-lookup test is retained separately. Its 78% score measures source
identification and cannot substitute for this factual passage-relevance score.

The dataset includes hard negatives from irrelevant table-of-contents pages,
consent templates, individual-patient withdrawal rules, background guideline
thresholds, and contradictory cloud-generated age criteria. Original PDFs are
the source of truth. See `docs/clinical-data-quality-findings.json` for the
cloud-text discrepancy that should be corrected before clinical use.

## Local source repair and retrieval experiment v2

`clinical-trial-passages-v2.json` retains the frozen questions and v1 judgments
for unchanged passages. The NCT01729156 source was extracted locally from the
original PDF into **a separate index** (`data/qdrant-repaired-v2`), with versioned
point IDs. All 51 original cloud chunks were quarantined, including unsupported
summaries; the 29 replacement chunks retain physical page headers and PDF hashes.
The raw cloud cache and lifetime page ledger remain unchanged.

The four predefined configurations compare 20/60 dense candidates and original/
NCT-removed semantic queries. NCT metadata filters always use the original query.
The v2 development pool contains 97 distinct question/passage pairs. Its 49 new
pairs were shuffled with ranks/scores/configurations hidden, reviewed by Codex
against original PDF pages, and assigned explicit grades. Unchanged judgments
were retained. This remains AI review, without independent human or clinician
validation. Partial age evidence (>50 only) is grade 1; a mere adult-consent
heading without a numeric minimum age is grade 0.

`docs/development-selection-rule-v2.json` defines the selection order before
scoring: P@5, hit@1, strict P@5, MRR@5, then lower uncached median latency.
The freeze report records the selection before heldout evaluation. New heldout
results must be reviewed without changing the selected retrieval settings.
Production defaults remain 20 candidates with the original semantic query.

From `backend/`, after the v2 index has been prepared:

```bash
export QDRANT_PATH=../data/qdrant-repaired-v2
export HF_HOME=../.cache/huggingface
export HF_HUB_OFFLINE=1
export LLAMA_CLOUD_PAGE_BUDGET=0
.venv/bin/python -m evaluation.validate_upgrade
# Only for a fresh experiment before a freeze exists:
.venv/bin/python -m evaluation.compare_retrieval
```

Run embedded Qdrant commands sequentially. `evaluation.upgrade_retrieval prepare`
creates the isolated index while holding the baseline lock; `repair` refuses to
overwrite its quarantine. `collect` only retrieves development questions. The
older pool builder now requires `--version` and writes versioned intermediate
files; it tolerates the absence of the quarantined cloud point and preserves the
existing frozen questions.

The completed heldout pool has eight additional reviewed judgments, saved in
`clinical-trial-passages-v2-heldout-pooled.json`; development examples are unchanged.
The heldout report is `docs/heldout-retrieval-v2.json`. See
`docs/retrieval-upgrade-v2.md` for measured results and local runtime settings.
