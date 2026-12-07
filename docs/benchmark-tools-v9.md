# Benchmark preparation v9 — NOT FROZEN

Independent reviews are pending. No tuning, model download, retrieval experiment or cloud operation was performed. Existing development packets and reviewer forms are unchanged. The configured cloud upload budget stays at zero.

## Compare completed reviews later

`backend/evaluation/compare_reviews_v9.py` accepts the two **completed** reviewer CSVs:

```sh
backend/.venv/bin/python backend/evaluation/compare_reviews_v9.py \
  --left /path/to/completed-a.csv --right /path/to/completed-b.csv \
  --report /path/to/comparison-v1.json \
  --blank-adjudication /path/to/adjudication-blank-v1.json
```

It compares answerability, decision, reference-answer text and page literally, retaining all differing values. Whitespace and page formatting differences remain visible for humans to resolve. It rejects blank identities, incomplete rows, duplicate/mismatched IDs and stale query/pack pairs. It cannot authenticate a supplied human identity. The adjudication file is exactly `{ "disputed-id": {} }` for disputed IDs only; no answers, identities or decisions are generated. Existing output paths are refused. No actual completed reviews were available or compared. Unit tests create conspicuously SYNTHETIC temporary CSVs only.

## Reranker-only harness — code/config only

Configuration: `config/reranker-experiment-v9.json`; implementation: `backend/evaluation/reranker_harness_v9.py`.

The gate runs before imports/model loading and requires the hash-matching v8 development freeze packet and marker, independent-review provenance and boolean answerability. Neither exists now. It rejects test questions and threshold changes. Local-only loading with pinned full commit revisions and remote code disabled prevents network weight downloads. MedCPT uses PyTorch weights-only loading; incompatible installed versions must fail rather than fall back to unrestricted pickle loading.

| Model | Immutable revision | Upstream license | Native token limit | Input and score | Approx FP32 weights / planning RAM |
| --- | --- | --- | ---: | --- | --- |
| Current MiniLM cross-encoder | `233902d25c440f23af6f7d6e94d2946bac0bee0a` | Apache-2.0 | 512 | Paired query, passage; scalar relevance logit | 0.091 GB / roughly 1–2 GB |
| BAAI/bge-reranker-v2-m3 | `953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e` | Apache-2.0 | 8192 | Paired query, passage; scalar relevance logit, larger is more relevant | 2.27 GB / roughly 4–8 GB |
| ncbi/MedCPT-Cross-Encoder | `71caf65d4927987813984f54c284405a13fcca49` | Public domain, as designated by upstream model card | 512 | Paired biomedical query, article/passage; scalar logit | 0.438 GB / roughly 2–4 GB |

Memory figures are estimates, **not measured process RAM/VRAM or guarantees**. Tokenizer, framework and activation storage add overhead; batch and sequence length matter. All three use the same 512-token pair cap, CPU FP32, batch eight, longest-first truncation and three timing repetitions. BGE's larger native context is deliberately unused in this experiment. No prompts, query rewriting or per-model score calibration are applied. Raw logits are used only to order passages within the same query/model, never compared numerically between models.

Metadata references: [MiniLM model card](https://huggingface.co/cross-encoder/ms-marco-MiniLM-L6-v2), [BGE pinned tree](https://huggingface.co/BAAI/bge-reranker-v2-m3/tree/953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e), [MedCPT pinned tree](https://huggingface.co/ncbi/MedCPT-Cross-Encoder/tree/71caf65d4927987813984f54c284405a13fcca49), [MedCPT card](https://huggingface.co/ncbi/MedCPT-Cross-Encoder). The current MiniLM ID contains `L-6`; upstream redirects to canonical `L6`. License descriptions reproduce upstream designations, not additional medical-use certification.

### Future input/output contract

No candidate pool was generated. After review, adjudication, freeze and separate experiment authorization, save one development-only candidate pool and reuse it unchanged for every model. The harness contains no retriever. `development_freeze_sha256` binds the frozen packet; `fixed` must exactly equal configuration. `queries` contains `question_id`, unchanged `query`, and up to 60 unique candidates, each with `point_id`, `nct_id`, `content`, `content_sha256`. Fewer than 60 are allowed only when retrieval returns fewer; the same list is shared by all models. Stable point-ID tie breaking applies. Source provenance and text hashes are checked; provenance authenticity still requires the trusted pool producer.

Fixed retrieval: all-MiniLM-L6-v2 revision in config, 384 dimensions, existing `data/qdrant-v3` collection `clinical_protocols_v2`, pinned SQLite hash, 60 candidates, equal dense/BM25 RRF with constant 60, current NCT stripping and noise filter, top five, no threshold. The harness never opens or alters the index. Index fingerprint checking and identical candidate pools prevent a hidden retrieval change from masquerading as a reranker gain.

Future rank CLI takes `--action rank --candidate-pool ... --output NEW-VERSION.json --execute`. It writes rankings and reranker latency only. Model load, retrieval, warmup, queueing and transport are excluded from latency. No end-to-end speed claim follows.

Quality requires a separate blinded passage-label step. Passage judgments contain `reviewer_type: independent_human`, two supplied `reviewer_ids`, the freeze hash, and `labels[question_id][point_id]` grades 0 irrelevant, 1 partial, 2 direct. Resolve reviewer disagreements outside the harness; missing grades cause refusal. Freeze question answerability alone cannot label individual retrieved passages. Future score CLI takes `--action score --rankings ... --judgments ... --output NEW-VERSION.json --execute`. Never manufacture these inputs.

Metrics are macro means on reviewed answerable development questions: fixed P@1/3/5 = relevant returned passages divided by fixed k, missing slots counted as misses; strict P@k uses grade 2 only. Returned precision divides by actual returned count (undefined for no returns); fill rate is returned/k. Coverage separately measures the fraction of answerable queries with any return, **not recall or correctness**. Negative question count is reported separately and not mixed into precision denominators. Rerank-only p50/p95 and timing sample counts are separate. No threshold selection is implemented. No current benchmark result or expected improvement is claimed.

## New test authoring

`data/benchmark-v9/test-source-pack-v9.json` and its identical shareable `docs/benchmark-test-source-pack-v9.json` contain 100 AI-assisted UNREVIEWED proposals across 20 trials disjoint from the development pack: 80 answer candidates and 20 proposed hard negatives. Every `expected_answerable` remains null. Source references pin PDF SHA256, URL, physical page and literal excerpt. Negative context excerpts do not prove absence. `reference_answer_candidate` is a source excerpt for review, not a validated gold answer; reviewers must check sufficiency, scope and contradictory passages.

`docs/benchmark-test-source-audit-v9.json` records 100 literal anchors checked against original PDF hashes/pages. NCT04215523 has letter-spaced extraction and is explicitly flagged for visual verification. This mechanical audit is not clinical source verification or independent review. Do not evaluate, tune on, freeze or report performance from these proposals. The existing development pack and forms were not edited.
