# Consolidated project metrics

Compiled from recorded evidence on 6 December 2026. This is an inventory, not a new model or retrieval benchmark. [Machine-readable values and input hashes](metrics-inventory-v6.json).

## Primary retrieval results — historical v3 fresh evaluation

Twelve fresh answerable questions across four known-NCT trials; top five chunks; AI-reviewed labels checked against original PDFs. There were no negative controls in this fresh set.

| Metric | Value | Interpretation |
| --- | --- | --- |
| Precision@5 | 56.67% | Grade 1 or 2 passages / five result slots |
| Strict precision@5 | 48.33% | Grade 2 passages / five result slots |
| Hit@1 | 12/12 (100% on this set) | Every query had a relevant first result; all first passages were grade 2 |
| Hit@5 | 12/12 (100% on this set) | At least one relevant result in the top five |
| MRR@5 | 1.000 | First relevant result was at rank one for each query |
| Independent answer accuracy | Not measured | Retrieval relevance is not generated-answer correctness |
| True corpus-wide recall / answer F1 | Not measured | Exhaustive relevance and independently graded answers are unavailable |

## Exploratory metrics calculated from the frozen judgment pool

| Derived metric | Value |
| --- | --- |
| Pool-relative macro recall@5 | 100.00% |
| Pool-relative macro retrieval F1@5 | 70.14% |
| Pool-relative graded NDCG@5 | 0.9647 |

These denominators use only reviewed passages in incomplete pools, partly constructed from retrieved candidates. The 100% pool-relative recall is not evidence of exhaustive retrieval. The NDCG value is rank quality, not accuracy or precision. Retrieval F1 is not answer/classification F1. Do not use these as substitutes for the unsupported 95% precision claim. See the JSON for per-query scores and formulas.

## Retrieval speed — separate historical experiments

| Metric | Value | Scope |
| --- | --- | --- |
| Fresh-set uncached p50 | 231.35 ms | Historical v3 fresh set, three rounds |
| Fresh-set uncached p95 | 300.52 ms | Historical v3 fresh set |
| Fresh-set cold result-cache p50 | 396.25 ms | Different cache state from warm repeats; not full process/model startup |
| Repeated-result cache p50 | 0.02675 ms | In-process cache hits only; excludes network/model answering |
| Repeated-result cache p95 | 0.03125 ms | Same repeated-query cache-hit scope |
| Comparison baseline p50 | 470.19 ms | CPU dense20, development questions |
| Comparison optimized p50 | 278.94 ms | MPS hybrid60 plus selected optimizations, same development questions |
| Comparison reduction | 40.68% | Combined profile/hardware change; not an isolated algorithm gain |

Do not combine the fresh-set 231.35 ms with the separate comparison baseline to invent a new improvement percentage. Cache-hit gains do not describe unseen-query retrieval.

## Workflow speed — historical v3 benchmark

| Metric | Value |
| --- | --- |
| Questions per batch / rounds / concurrency | 4 / 3 / 4 |
| Median sequential batch | 12.097 s |
| Median concurrent batch | 5.572 s |
| Measured speedup | 2.171× |
| Derived sequential batch throughput | 0.331 questions/s |
| Derived concurrent batch throughput | 0.718 questions/s |

Throughput is calculated as four divided by the median batch time. It is not sustained production capacity. Retrieval cache was primed in both arms; independent questions overlap, while dependent agents within one question stay sequential. These numbers predate v6 persistence/evidence changes.

## Current v6 development smoke check

| Metric | Value |
| --- | --- |
| Questions | 4 known development questions |
| Verifier-supported answers | 4/4 |
| Original-source/numeric checks passed | 4/4 |
| Abstentions in this final check | 0/4 |
| Observed median retrieval stage | 1.117 s |
| Observed median analysis stage | 4.495 s |
| Observed median verification stage | 3.350 s |
| Median sum of agent stage times | 9.152 s |
| Range of summed stage times | 8.665–13.183 s |

This check was used during development; intermediate failed runs are retained. Four accepted answers do not establish 100% answer accuracy, a broad abstention rate or independent faithfulness. Stage sums exclude queueing, delivery and checkpoint overhead. Cold/warm/load conditions were uncontrolled; these are observations, not a v3/v6 performance comparison. Median stage values do not sum to the median of per-question totals.

## Scale, verification and cost boundaries

| Metric | Value |
| --- | --- |
| Distinct indexed public PDFs | 150 |
| Physical PDF pages | 10,775 |
| Canonical v3 chunks | 45,925 |
| Agent nodes / embedding dimensions | 3 / 384 |
| Backend tests passed in v6 acceptance | 146 |
| Protected baseline artifacts / prior reports preserved | 112 / 72 |
| Known npm advisories after v6 migration | 0 database findings; not a security guarantee |
| Historical LlamaParse documents / reserved pages | 4 / 20 |
| Current configured cloud upload budget | 0 pages |
| New v6 cloud uploads | 0 |
| Cloud account balance / independently verified billed cost | Not measured |

Checkpoint restart, duplicate prevention, token rejection, reconnect and nginx route checks passed, but there is no uptime SLA or population-level reliability estimate.

## Historical sets must remain separate

| Evaluation | Answerable questions | P@5 | Strict P@5 | Hit@1 | Hit@5 | MRR@5 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Original v1 baseline | 24 | 40.00% | 29.17% | 83.33% | 91.67% | 0.875 |
| v2 heldout | 12 | 60.00% | 36.67% | 100% | 100% | 1.000 |
| Selected v3 development | 12 | 41.67% | 36.67% | 83.33% | 91.67% | 0.875 |
| v3 fresh | 12 | 56.67% | 48.33% | 100% | 100% | 1.000 |

V1 had four missing-trial controls; v2 heldout and v3 development had two each, all returning no evidence. These easy exact-filter negatives are not a hard-negative or clinical-abstention benchmark. Different corpus/settings/label versions and question sets prevent treating the rows as a simple apples-to-apples improvement trend.

## Still unmeasured

Independent answer accuracy; true corpus recall; answer-level precision/recall/F1; independently graded hallucination and faithfulness; clinical safety; hard-negative abstention quality; representative production end-to-end p50/p95/p99; sustained throughput; resource/token distributions; public load/error rates; actual billing totals; broad prompt-injection resistance; browser interaction; full backend/Qdrant Compose runtime.

Sources: [fresh retrieval](fresh-retrieval-v3.json), [latency comparison](retrieval-latency-v3.json), [workflow benchmark](workflow-benchmark-v3-structured.json), [v6 model check](runtime-evidence-v6.json), [v6 verification](verification-v6.json), [nginx check](deployment-verification-v6.json), [dependency audit](dependency-audit-v6.json).
