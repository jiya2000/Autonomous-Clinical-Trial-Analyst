# V3 engineering results

The three-agent application now has an explicit local profile with hybrid retrieval,
Apple GPU inference, schema-constrained answer/citation output, PDF page links,
and real HTTP/WebSocket integration evidence. Baseline v1/v2 indexes, annotations,
reports and the cloud ledger remain intact. No additional cloud uploads or billing
activation occurred; the upload budget remains zero and 20 lifetime pages remain reserved.

| Target | Observed evidence | Scope |
| --- | --- | --- |
| Three agents | RetrievalAgent, AnalysisAgent, VerificationAgent | Dependent stages; independent questions overlap |
| 150 documents / 500 pages | 150 PDFs, 10,775 physical pages, 45,925 chunks | Every source PDF hash and page count checked |
| 95% retrieval precision | **Not established**; fresh P@5 56.67%, strict P@5 48.33% | 12 fresh questions across four additional trials; AI-reviewed |
| Top-one retrieval | 12/12 first passages graded 2 | Small trial-scoped set, not independent clinical validation |
| 40% lower retrieval latency | **40.68% lower uncached median**, 470.2 → 278.9 ms | Same 12 development questions and corpus; CPU dense20 baseline vs MPS hybrid60; result cache disabled |
| Twice-as-fast processing | **2.17× median speedup** | Three sequential/concurrent comparisons of four actual local Llama3 workflows; four verified answers per batch |
| Live visibility | Passed native API and frontend proxy integration | Real HTTP/WebSocket, agent events, source pages and excerpts |

The latency experiment warms models and reports cold-index samples separately.
It is not a corpus-wide discovery or distributed-server benchmark. The workflow
experiment uses the same graph, queries, model, token limit and retrieval cache
conditions in both modes. Its serial times were [21.649165166076273, 11.952920124982484, 12.096551458002068];
concurrent times were [5.7457414999371395, 5.5718706250190735, 5.49961495900061]. Small samples and machine
load limit generalization. These are new measurements, not proof of the state
when a resume was submitted.

## Implementation

- BM25 plus dense retrieval with reciprocal-rank fusion, then cross-encoder reranking.
- Exact NCT filtering retained. Local scoped vectors/postings are cached with TTL,
  ingestion invalidation, copy isolation and bounded storage. This cache accelerates
  vector access; the result cache was disabled in the latency experiment.
- Document-layout detection removes repeated-dot-leader TOC candidates. The existing
  160-word chunking remains; section-aware rechunking and stronger models were not
  deployed. The development whole-study stopping-rule question remains a miss.
- Original PDF text replaces all four unverified cloud outputs in v3; raw cloud
  Markdown/cache and old indexed passages are retained for audit. This does not
  establish that every original cloud passage was wrong. Future generated parses
  still need original-source review before use as clinical evidence.
- Grouped citations are parsed correctly; every cited ID must be in range.
  The local profile uses JSON Schema with integer citation IDs. Malformed answers,
  citation references and verifier responses fail closed. Verification still uses
  the same LLM and is not independent factual validation.
- Sources expose point IDs, physical PDF pages, PDF links and exact retrieved excerpts.
- Reingestion removes old versioned point IDs for the canonical source after a
  complete replacement, preventing duplicate repaired chunks from accumulating.

## Evaluation integrity

The v3 grid was selected on the original development trials only. It improved
P@5 to 41.67% and Hit@1 to 83.33%. The selected grid configuration was frozen
before fresh retrieval. Four additional trials were sampled with seed 2028,
excluding the previous eight evaluation trials. Twelve factual questions and 13
original-PDF references were frozen before their retrieval. Sixty shuffled
question/passage pairs were graded with ranks/scores hidden and checked against
original PDF pages. Labels are AI-reviewed, not independently human- or
clinician-validated. The fresh set has no hard semantic negative controls.

Do not silently replace P@5 with top-one relevance to claim 95%. Narrow factual
questions often have only one or two useful passages. The denominator remains
five, including missing slots. A larger independently reviewed test set is needed
before making a general precision claim. Further tuning now needs another fresh
heldout set; v3 fresh results must not become a tuning target.

Earlier runtime evidence is retained: `workflow-benchmark-v3.json` measured 1.97×
with three verified answers per batch; `workflow-benchmark-v3-concise.json`
measured 2.28× with two. The final schema-constrained profile is reported above
because it verifies all four answers. Rejected malformed/all-abstention diagnostic
runs were not counted as timing evidence.

## Run the measured local profile

From the repository root, in separate terminals:

```bash
sh backend/scripts/serve_parallel_ollama.sh
sh backend/scripts/run_v3.sh serve
npm --prefix frontend run dev
```

Open http://localhost:3000. The profile uses the already installed local
`llama3:latest`, the isolated `data/qdrant-v3` index, and cached MiniLM models.
It does not edit `.env`. Apple MPS is the tested device; set
`INFERENCE_DEVICE=cpu` when running without Apple GPU support, with different
performance expectations. Stop the application before opening that same embedded
index from another process. Never reset the cloud ledger or enable new uploads
for these experiments.

## Evidence

- `docs/pdf-ingestion-report-v3.json`: full corpus, baseline hashes and fingerprint.
- `docs/development-comparison-v3.json`, `docs/retrieval-freeze-v3.json`: selection.
- `docs/fresh-retrieval-v3.json`, `docs/fresh-annotation-review-v3.json`: fresh evaluation.
- `docs/retrieval-latency-v3.json`: paired uncached timings and quality.
- `docs/workflow-benchmark-v3-structured.json`: final workflow timing and answers.
- `docs/live-integration-v3-structured.json`, `docs/frontend-integration-v3.json`: live paths.
- `docs/verification-v3.json`, `docs/claim-status-v3.json`: acceptance and honest claims.

62 backend tests, frontend production build, pip check, compileall, Compose
configuration and diff-whitespace checks passed. Native runtime was tested;
Docker deployment was not, because the daemon was unavailable. Browser visual
rendering was not automated.
