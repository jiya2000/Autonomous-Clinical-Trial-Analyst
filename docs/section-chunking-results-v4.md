# Section-aware chunking: development experiment v4/v4b

Implemented an opt-in, original-PDF-grounded chunker and compared it with the unchanged v3 retrieval profile. **Keep v3 active:** neither section variant improves overall development quality. No heldout or fresh-test queries were retrieved in this experiment.

| Variant | P@5 | Strict P@5 | Hit@1 | Strict Hit@1 | Hit@5 | CPU uncached median |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| v3 fixed baseline | 41.67% | 36.67% | 83.33% | 83.33% | 91.67% | 627.5 ms |
| v4 initial sections | 41.67% | 30.00% | 66.67% | 58.33% | 83.33% | 625.7 ms |
| v4b refined sections | 40.00% | 33.33% | 75.00% | 75.00% | 91.67% | 580.2 ms |

The comparison uses the same frozen hybrid60/NCT-stripped/local-exact/TOC-filtered retriever, embeddings and reranker, with CPU inference and four threads in both arms. Three timing rounds cover the same 12 answerable development questions and two absent-trial controls. Result-cache gains are reported separately. These timings are not the earlier CPU-vs-MPS latency experiment or a new concurrency measurement.

The refined variant fixes the primary-safety-endpoint top-one miss, but loses the minimum-age and ABI-interval top-one hits. The whole-study stopping-rule question still has no relevant top-five result, despite its original source passages being preserved in the index. This does not support 95% retrieval precision.

## Implementation

- Opt-in `chunking_strategy="sections-v4"` and `"sections-v4b"` in `index_protocol_markdown`; fixed chunking remains the default.
- Section headings and paragraph/list/table boundaries guide grouping. Soft target 160 words, hard body limit 280, zero overlap. Oversized blocks split at item/row or sentence boundaries, with an explicit boundary-split flag; unavoidable word splits remain a documented fallback.
- Repeated margin banners, consistent printed-page counters and TOC dot leaders are removed with line/page/reason audit entries. Numeric operators, units and PDF font glyphs are not rewritten.
- Body pages remain hard boundaries. Heading context may refer to an earlier physical page, with all source spans and their pages retained. Complex PDF table columns and cross-page tables are not reconstructed as native tables.
- v4b recognizes short inline field headings, avoids isolated names/status words as headings, limits inherited context to likely page continuations, enforces soft packing between atomic blocks, and combines short sibling subsections with a shared heading prefix. The original v4 algorithm remains reproducible with refinement disabled.
- New UUIDs include the chunking strategy; original PDF SHA256 remains the canonical source identity. Citation output exposes body page, contributing pages and heading page.
- All existing indexes, datasets, reports and the cloud ledger are preserved. The explicit v3 startup profile remains unchanged.

## Scope and integrity

Two copied indexes were created: `data/qdrant-v4-sections` and `data/qdrant-v4b-sections`. Only four development PDFs were reindexed. Their fixed baseline had 519 chunks; the initial variant has 636, and the refined variant 758. The remaining 146 documents have 45,406 unchanged point IDs/payload fingerprints. Total index sizes are 46,042 and 46,164 points respectively.

The initial pool contains 64 explicitly AI-reviewed question/passage pairs. The refined pool contains 63: 38 newly reviewed pairs and 25 judgments reused only when question, source, content fingerprint and physical-page provenance were identical. Candidates were shuffled with ranks/scores hidden during review. Reference matches only selected review anchors; they did not assign relevance grades. Labels are not independently human- or clinician-validated.

The first comparison exposed a Hit@1 regression. One refinement was recorded in `docs/upgrade-policy-v4b.json` before its retrieval/scoring. Both results are retained, and no heldout results were used to choose between variants. P@5 retains a denominator of five; changed chunk granularity changes the number of distinct relevant passages, so completeness/top-one metrics are reported alongside it.

## Verification

- 80 backend tests passed; compileall and diff whitespace checks passed.
- Original-source validation checked 1,748 spans for v4 and 1,830 for v4b.
- All 20 original development reference spans remain present in indexed chunks on the cited physical pages; this does not mean they rank in the top five.
- 45,406 untouched point payloads match v3 exactly; previous index files, annotations, reports and ledger match saved hashes.
- Upload budget stayed zero; no cloud uploads, new model downloads, LLM calls, commits or pushes occurred.
- No background jobs remain.

Reports: `docs/development-baseline-v4.json`, `docs/development-sections-v4.json`, `docs/development-sections-v4b.json`, `docs/verification-v4.json`, `docs/verification-v4b.json`. New annotations are versioned under `backend/evaluation/datasets/clinical-trial-passages-v4-development.json` and `clinical-trial-passages-v4b-development.json`.

The new chunking remains a development option. Do not promote it or replace the v3 performance/accuracy claims without better development evidence and another untouched evaluation.
