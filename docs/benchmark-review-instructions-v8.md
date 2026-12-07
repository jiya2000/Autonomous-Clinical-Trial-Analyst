# Benchmark-first checkpoint — independent reviews required

No tuning is authorized until the benchmark/review freeze gate is met. The next model experiment remains a reranker-only change, with the current embeddings/index fixed. Development-only threshold tuning follows that. A separately versioned embedding collection is conditional on reranker gains plateauing. Query rewriting and chunking diagnosis remain later.

## Exact status

| Item | Status |
| --- | --- |
| Full proposed benchmark | 150 draft questions across 30 trials; **not completed or frozen** |
| Development source packet | 50 questions across 10 trials with manifest-pinned PDF/page/quote anchors checked |
| Answerable development references | 40 source-backed candidates; authored/checked with AI assistance |
| Proposed hard negatives | 10 with scope/context evidence; answerability/absence not yet established |
| Remaining test questions | 100 still require careful source authoring/verification and independent reviews |
| Actual independent human reviews received | 0 |
| Development/full benchmark freeze | Neither frozen |
| Tuning, new retrieval/model calls or new metric results this turn | None |

The development packet is a concrete 30–50-question starting point, not a claim that the entire 150-question benchmark is finished. Exact original quote occurrence proves provenance, not semantic correctness or that an unsupported answer is absent elsewhere in the protocol. In particular, hard negatives must not be labeled from a search miss or one adult-eligibility excerpt alone.

[Source audit](benchmark-source-audit-v8.json) records 50/50 original quote anchors, 40 answerable reference candidates and ten pending negative candidates. These counts are workflow status, not precision or accuracy measurements. Original files were checksum-checked, references belong to the correct NCT and physical pages were verified. The source for NCT04738591 self-identifies as an automatic translation; source-language checking may be needed before accepting its references.

The exact questions were revised from v7 templates where needed. For example, a non-drug app study asks about its actual software intervention rather than a fabricated milligram regimen. The retrospective emulation asks about its real exposure/comparator and modified MACE definition rather than assuming an interventional dosing design. Background age statistics and table-of-contents entries were not accepted as enrollment/endpoint reference answers.

## Files

- [Author/source packet](benchmark-development-source-pack-v8.json): proposed references and exact evidence for the 50 development questions. **Do not send the proposed answers to reviewers before their first independent pass.**
- [Reviewer A blank form](benchmark-reviewer-a-v8.csv).
- [Reviewer B blank form](benchmark-reviewer-b-v8.csv).
- [Expected freeze refusal](benchmark-freeze-status-v8.json): the actual command rejected blank forms and created no frozen output.

The forms are independently ordered and expose question text, trial identity, PDF URL and page hints. They omit proposed answerability labels, author answers, model outputs, relevance ranks and scores. There are no prefilled human identities or labels. Copy each blank form to a different real reviewer; do not fill both on their behalf or have AI impersonate either reviewer.

Reviewers should have enough clinical-document literacy to interpret the selected protocol sections. Two peers can be independent annotators, but that alone is not clinician validation or a regulatory safety assessment. Reviewer IDs in CSV are declarations, not authenticated identities; the project owner must retain the actual provenance of the reviews.

## Instructions for each reviewer

Work independently for the first pass. Do not see the other reviewer's answers or discuss disputed items before both raw files are saved.

1. Open the original PDF URL. Use the physical page hint to find the source, then inspect surrounding sections needed to resolve population, timepoint, route and arm context.
2. Fill `reviewer_id` with your consistent identity and `reviewer_type` with `independent_human` for every reviewed row. Leave the question ID, text, NCT, source ID and pack hash unchanged.
3. Set `decision` to `accept` only if the question is clear, correct in scope and suitable for the benchmark. Use `revise` if it needs changes; that intentionally blocks freezing until the author revises the packet and reviews are refreshed.
4. Fill `expected_answerable` with literal `true` or `false`. A false-premise question may need a justified rejection/correction. The reference should not infer a treatment dose for an absent arm or route.
5. Write your own `reference_answer`. For answerable questions, give an exact supporting `reference_quote` and physical `reference_page`. Preserve inequalities, units, assessment times and population/arm scope. Use the `source_id` of the referenced original document.
6. For unanswerable/unsupported questions, review the complete protocol, set `full_protocol_reviewed=true`, and explain why no supported answer is available. A single excerpt or failed keyword search is not sufficient. Cite relevant scope evidence where possible.
7. Fill `rationale`, including any ambiguity, translation/font/layout problem or alternative interpretation. Do not silently reinterpret the question to make a convenient answer fit.
8. Save the completed CSV without changing or removing the `pack_sha256` column.

Negative proposals are not automatically correct. For example, an adults-only criterion may support rejecting a request about a pediatric study arm, but reviewers must ensure it refers to the actual study population and that the PDF does not contain a separate relevant cohort. If the question is merely an implausible distractor or ambiguous rather than a useful hard negative, mark it for revision.

## Adjudication and freeze

The authoring packet SHA-256 is included in every row. Editing the authored question packet after reviews makes those forms stale; regenerate forms and obtain review of the revised version rather than editing hashes to bypass the gate.

The freeze command requires two distinct reviewers' complete files. Answerability disagreement and differing reference-answer text require a separate adjudication record. Exact text differences can be harmless paraphrases, but the script deliberately refuses to guess semantic equivalence. Preserve both raw review files and record the adjudication rationale.

Example adjudication JSON, keyed by the disputed question ID:

```json
{
  "v7-001": {
    "adjudicator_id": "<actual-adjudicator-id>",
    "rationale": "<reason grounded in the original protocol>",
    "chosen_reviewer_id": "<one of the two actual reviewer IDs>"
  }
}
```

After actual independent reviews are complete, from `backend`:

```sh
.venv/bin/python -m evaluation.benchmark_v8 freeze \
  --development-only \
  --pack ../docs/benchmark-development-source-pack-v8.json \
  --review-a <completed-reviewer-a.csv> \
  --review-b <completed-reviewer-b.csv> \
  --adjudication <adjudication.json>
```

Omit `--adjudication` only when the reviews have no disagreements requiring resolution. This produces an explicitly **development-only** frozen packet and hash, with 30–50 accepted development questions and at least five independently confirmed hard negatives/unanswerables. It does not claim that a 150-question benchmark is frozen.

Full freezing requires an authored 150-question pack with at least 50 development/100 test questions, trial-disjoint splits, original evidence and both complete reviews. The full gate also requires at least five development and ten test negatives. The current 100 test templates do not meet that gate. All frozen outputs refuse overwrite.

Question/reference freezing is only the foundation for ranking evaluation. P@k later needs independently reviewed passage relevance labels for the scored candidates; a reference-answer CSV is not an exhaustive relevance pool. Keep final test questions/rankings out of development decisions and publish final quality numbers only after a separately frozen evaluation.

## What has been tested

Eight new benchmark-gate regression tests cover source/page/trial mismatches, reviewer-ID-only bypasses, reused reviewer identities, stale hashes, negative full-protocol review, unadjudicated reference differences, development-vs-full freeze boundaries and blank/blinded form behavior. The full backend suite passes **163 tests**.

The freeze command was actually run against the blank forms. It refused with `Independent human reviewer declaration required`; no frozen development/full output was created. That is the correct state until real reviews exist. No reviewer identities, independent labels or freeze success have been fabricated.

Source-page extraction caches for all 30 selected trials are local under `data/benchmark-v8/`; their existence is not a claim that all 150 question/reference meanings have been verified. The remaining 100 test questions still need source authoring and independent verification. No model download, LLM inference, retrieval ranking, threshold/model tuning or cloud spending occurred in this benchmark-first step.
