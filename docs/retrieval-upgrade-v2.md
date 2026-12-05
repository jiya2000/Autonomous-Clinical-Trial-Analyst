# Local source repair and retrieval experiment v2

The baseline archive, index, frozen questions, v1 annotations and baseline clinical reports are preserved. The cloud ledger/cache is unchanged; uploads remain disabled. No billing activation, cloud parsing or LLM inference was used.

The affected NCT01729156 protocol was reparsed locally from the original SHA256-pinned PDF. All 51 cloud chunks are quarantined; the isolated v2 index has 29 page-preserving replacement chunks (45,946 total points). This fixes the known source discrepancy only in the isolated index. Production still points wherever its existing QDRANT_PATH specifies; the baseline index still contains the original cloud text for reproducibility.

| Development configuration | P@5 | Strict P@5 | Hit@1 | Uncached median |
| --- | ---: | ---: | ---: | ---: |
| 20 candidates, strip NCT=False | 30.00% | 26.67% | 66.67% | 440.5 ms |
| 20 candidates, strip NCT=True | 31.67% | 26.67% | 75.00% | 422.3 ms |
| 60 candidates, strip NCT=False | 35.00% | 31.67% | 66.67% | 957.8 ms |
| 60 candidates, strip NCT=True | 38.33% | 33.33% | 75.00% | 957.6 ms |

Selection used the predefined quality-first metric order, then latency. The frozen winner is 60 candidates with NCT removed from embedding and reranking text; exact NCT metadata filtering remains. Compared with 20/original on the same repaired corpus, P@5 improves by 8.33 percentage points while median uncached latency increases about 2.17x. This is a quality/latency tradeoff, not a speed improvement. The historical v1 development score was 28.33%; the repaired 20/original result is 30.00%, so corpus repair and retrieval tuning must not be conflated.

Heldout was evaluated only after settings freeze. Eight new heldout judgments were reviewed with ranks/scores hidden and saved in `clinical-trial-passages-v2-heldout-pooled.json`; development examples remain byte-for-byte equivalent as JSON objects. No settings were changed after heldout exposure. The original v2 dataset remains unchanged and pinned in the freeze report.

Heldout: P@5 60.00%, strict P@5 36.67%, Hit@1/Hit@5 100.00%/100.00%, MRR@5 1.000. Both absent-trial controls returned no results. Historical heldout P@5 was 51.67%; these are the same small 12-question trial-scoped sample, not fresh independent clinical validation.

Labels are AI-reviewed, not independently human- or clinician-validated. Precision denominator remains five; partial support is grade 1 and complete/direct support grade 2. The 95% clinical precision target remains unsupported. No updated workflow concurrency claim was measured. Other cloud-parsed documents still require source audit. Dense retrieval still misses the whole-study stopping rule on development; lexical retrieval and section-aware chunking remain future experiments.

To use the experimental settings locally from `backend/` (stop any process owning that same index first):

```bash
export QDRANT_PATH=../data/qdrant-repaired-v2
export RETRIEVAL_CANDIDATES=60
export RETRIEVAL_STRIP_NCT=true
export LLAMA_CLOUD_PAGE_BUDGET=0
export HF_HOME=../.cache/huggingface
export HF_HUB_OFFLINE=1
```

Production defaults remain unchanged. Validation: `evaluation.validate_upgrade`. The comparison command refuses to retune an existing freeze; heldout scoring refuses to overwrite its saved report. All original PDFs and cached cloud Markdown remain available.
