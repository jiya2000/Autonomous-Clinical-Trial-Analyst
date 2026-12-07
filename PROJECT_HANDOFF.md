# Clinical Trial Analyst project handoff

Saved 5 December 2026. Read this file before resuming work after clearing the chat. Repository: `/Users/aditisharma/Downloads/autoclinical/Autonomous-Clinical-Trial-Analyst`.

## Current continuation entry point

The complete maintained implementation overview is [IMPLEMENTATION.md](IMPLEMENTATION.md), covering through v5. Read it and the latest section below before using older stopping-point instructions. The user explicitly authorized publishing all clinical-project changes and maintaining this record on 6 December 2026. Update it after future implementation changes; preserve historical reports and the zero cloud-upload budget.

## Resume instruction

Read PROJECT_HANDOFF.md and the referenced reports. Continue the approved source quality repair and development split retrieval experiments. Preserve the baseline and spending cap. Verify the working tree before editing; do not assume pending upgrades are already implemented.

## User goal and authorization

Aditi is preparing for a Google Forward Deployed Engineer Intern Summer 2027 interview. The submitted resume describes this project as a three agent LangGraph/FastAPI clinical document analyst with Qdrant, LlamaParse, 150+ documents / 500+ pages, 95% retrieval precision, 40% retrieval latency reduction, twice as fast concurrent processing, and live WebSocket monitoring. The user wants a working, defensible project and approved improvements. Do not invent measurements or promise that the numeric claims will be achieved. New code cannot establish what existed when the resume was submitted.

The user prefers free/local operation and a very small capped cloud sample. No paid billing activation is authorized. Implement useful upgrades autonomously within that scope; do not repeatedly ask permission for routine reversible work.

## Original stopping point (superseded by the v2 continuation below)

The user approved brainstorming upgrades. The following implementation turn only READ code and tests before being interrupted for this handoff. It made NO upgrade changes and started no long jobs. Production retrieval still uses 20 dense candidates and includes NCT identifiers in embedding and reranker query text. The source discrepancy below is still present. Existing code and reports reflect the earlier completed implementation, not the proposed upgrades.

## Completed implementation

- Three LangGraph nodes: RetrievalAgent, AnalysisAgent, VerificationAgent. A question follows these dependencies sequentially; independent questions run concurrently with a shared bounded runner (default four).
- FastAPI health, batch analysis, and WebSocket endpoints. Queued/running events, agent start/completion events, request IDs and timings stream during execution. Frontend shows pending requests and source links.
- Lazy clients/models; SentenceTransformer all-MiniLM-L6-v2, normalized 384 dimensional embeddings; unnamed Qdrant vectors and `content` payload. Cross encoder ms-marco-MiniLM-L-6-v2 reranks 20 candidates to five.
- Exact NCT metadata filtering when an identifier is detected. Bounded TTL repeated-query cache (256 entries, 300 seconds), copy isolation, same-process ingestion invalidation. Thread-safe lazy Qdrant singleton.
- Grounded analysis and source IDs; verifier receives source evidence and must return strict JSON through JSON response mode. Malformed output, invalid boolean/schema, and invalid/missing citation references fail closed. Source-ID validity alone does not establish factual correctness. Analysis and verification use the same LLM.
- Unified PDF/JSON ingestion, stable UUID5 source/chunk IDs, batch embedding and stale chunk removal. Chunking currently 160 words with 24 word overlap. Local parsing lacks OCR and can preserve boilerplate/TOC noise.
- Localhost CORS and WebSocket origin checks, request and batch limits, frontend proxy and nginx routes, pinned backend dependencies and frontend lockfile, Docker configuration.
- Docker Compose syntax checked; daemon was unavailable, so deployed Docker runtime is unverified.

## Data and cloud budget

- `diabetes_trials.json`: 200 structured ClinicalTrials.gov study records, not 200 PDFs and not a page count.
- `data/protocols`: 150 distinct actual public protocol PDFs, 10,775 physical source pages. `docs/source-corpus.json` pins URLs, SHA256, paths and page counts.
- Initial local indexing: 612.85 seconds, 45,925 chunks. Current hybrid index: 45,968 chunks, 146 locally parsed documents and four LlamaParse documents.
- Cloud sample: NCT01729156 Prot_000.pdf (10 pages, 51 chunks), NCT02233088 Prot_ICF_000.pdf (6 pages, 25 chunks), NCT03457818 Prot_SAP_001.pdf (2 pages, 17 chunks), NCT03615755 Prot_003.pdf (2 pages, 8 chunks). Total 20 pages and 101 cloud chunks.
- User reported 10,000 free credits. The 20 page sample was estimated at 60 credits at the published three credits/page mode. Actual billing balance/charges were not queried; do not state an exact remaining balance.
- REAL KEY: `backend/.env`, private permissions and gitignored. Never print, commit, copy into a report, or include in backups. Preserve this file. `.env.example` contains placeholders.
- Current `LLAMA_CLOUD_PAGE_BUDGET=0`: uploads disabled. Keep it disabled for next upgrades. Hard maximum is 20 lifetime project pages, ten per document.
- CRITICAL `data/llamaparse-usage.sqlite3`: persistent ledger and cached cloud Markdown, 20 pages reserved, four completed documents. NEVER delete/reset it to bypass caps. Failed/uncertain attempts remain reserved; successful results are cached. No monthly automatic reset.
- Upload retry guard blocks repeated POST uploads while permitting polling. Explicit parse_page_with_llm mode, one worker, premium/auto off, physical max_pages. Local fallback handles missing key, cap, oversize or errors. Disabled-budget resume reused all 150 documents.

## Evidence and honest metrics

| Measurement | Result and scope |
| --- | --- |
| Clinical passage P@5 | 40% over 24 answerable questions; relevant grades 1 or 2 |
| Strict clinical P@5 | 29.17%, grade 2 only |
| Clinical Hit@1 / Hit@5 / MRR@5 | 83.33% / 91.67% / 0.875 |
| Development split | 12 answerable, P@5 28.33%, Hit@1 66.67%, Hit@5 83.33%, MRR 0.75 |
| Heldout baseline | 12 answerable, P@5 51.67%, Hit@1 and Hit@5 100%; small AI-reviewed sample |
| Missing-trial controls | Four returned no results; easy exact-filter controls, not hard semantic abstention |
| Separate title lookup smoke | 78% source-level P@5 on 20 title queries; not clinical precision |
| Repeated-query cache | About 99.9898% warm retrieval timing reduction; only repeated TTL queries, not general unseen-query latency |
| Real concurrent workflow | Median 1.6751494x (about 1.68x), not 2x; older corpus, historical result needing rerun after changes |

95% clinical precision and 2x processing are NOT established. Do not relabel title lookup as clinical accuracy or warm cache as unseen-query speed. `docs/claim-status.json` tracks claims. Claims evaluator may intentionally exit 1 while metrics remain unsupported.

Clinical report: `docs/clinical-retrieval-benchmark.json`, three timing rounds. Historical workflow report: `docs/workflow-benchmark.json`, Llama3, four isolated Ollama slots, 4096 context each, three four-question batches. Sequential seconds [82.9175,106.0808,98.2090], concurrent [68.0297,58.6270,38.4646]. Each batch had two verified answers and two abstentions. It predates the cloud corpus update. `docs/workflow-benchmark-default-server.json` is an invalid diagnostic with malformed verifier outputs and valid_for_resume=false; do not use it as evidence.

Latest recorded verification: 40 backend tests passed (0.91 seconds), frontend production build, pip check, compileall, Compose configuration and diff whitespace checks passed. See `docs/verification.json`. These are earlier checks, not a claim that new pending upgrades passed.

## Evaluation integrity

Canonical files:
- `backend/evaluation/datasets/clinical-trial-passages-v1.json`
- `backend/evaluation/datasets/clinical-questions-frozen.json`
- `backend/evaluation/datasets/README.md`

24 factual questions across eight trials, four missing-trial controls, 141 explicit question-passage judgments over 123 unique chunks. Forty supporting spans checked against eight original PDF files, physical pages and hashes. Labels are AI-reviewed by Codex, NOT independently human- or clinician-validated. Questions specify known NCT IDs, so this tests within-trial ranking, not corpus-wide discovery.

Grade 2 is direct/substantially complete support; grade 1 is correct partial/protocol-specific support; grade 0 is irrelevant, conflicting or incorrect. Precision denominator remains five. Narrow factual questions may have only one or two useful passages; retain P@5 and separately report top-one quality/coverage rather than quietly changing the metric to obtain 95%.

Development trials: NCT01729156, NCT03624023, NCT02001051, NCT03161327. Heldout trials: NCT05440968, NCT01650259, NCT02068885, NCT03406897. Each split has 12 answerable and two negative questions. Seven trials were sampled with seed 2027 from 15–90 page PDFs; NCT01729156 was included for the source discrepancy. Baseline heldout results exist; do not tune to them.

Questions and source facts preceded scored retrieval. Candidate review shuffled passages with ranks/scores hidden. Labels are pooled, not exhaustive. Evaluator rejects unjudged new results and stale content fingerprints: blindly review new candidates against ORIGINAL PDFs, version the annotations, never label unjudged results negative automatically. Corpus repair may alter chunk IDs/content and invalidate labels. Preserve v1 baseline; create a versioned successor and explicitly document changes. Builder/validator currently assume some v1 paths/IDs, including the known bad passage; adapt version handling without silently overwriting v1.

Negative NCT IDs 00000000,99999999,00000001,99999998 are absent from this index; do not claim globally nonexistent. Formal inclusion wording for question 4 was clarified before freezing due to inclusive vs strict age boundaries in a flowchart. TWB103 stopping rule on physical page 7 was visually verified (at least three subjects with grade 3+ events); text extraction uses a private font glyph, so preserve operator accuracy.

## Urgent source quality repair

`docs/clinical-data-quality-findings.json` records this unresolved issue:
- Original `data/protocols/NCT01729156/Prot_000.pdf`, physical page 5: formal age range 50–70.
- SHA256: `636966e7c83067863d208f7fe4fa1c677c85e5726fa375a2fbbf849235a0319f`.
- Public source: https://cdn.clinicaltrials.gov/large-docs/56/NCT01729156/Prot_000.pdf
- LlamaParse output contradicts the original with ages 18–75 in point IDs `2a3c54cd-0305-5a4b-996c-1f91dc38170a` and `5c361fae-1ba6-5da8-aaf6-f7fa5526b7de`.
- Correct existing inclusion passage: `1f5e422a-cf5c-59a4-9509-3284123125c1`.

Cloud text also includes suspicious generic summaries. Original PDFs are the source of truth. Preserve raw cached cloud output and audit findings; replace/reparse from original locally or quarantine unsupported generated text. Do not patch numbers merely to match expected answers. No extra cloud spending is needed. A verifier reading corrupt context may accept it; larger models do not fix that source problem. Baseline index was deliberately left unchanged to retain reproducibility.

## Approved next actions

1. Preserve baseline code, reports, dataset, ledger and Qdrant state before repairs. A handoff archive is described below.
2. Repair the known source discrepancy using original PDF evidence; preserve audit/raw output and distinguish extracted source evidence from generated summaries. Version the repaired corpus and affected annotations.
3. Tune only the development split: compare 20 vs 60 dense candidates, and original query vs NCT-ID-removed semantic query. Always retain exact NCT metadata filtering. Avoid case-specific hardcoding.
4. Blindly judge newly returned passages against original PDFs and version pooled labels. Report changes and relevance definitions transparently.
5. Choose settings on defined development metrics plus latency, freeze them, then evaluate heldout without further tuning. Report actual results even when resume targets are not reached.

Read-only diagnostic motivating step 3 (NOT production changes or a full scored experiment):

| Dev question | Original known-positive dense ranks; reranked ranks | NCT removed dense ranks; reranked ranks |
| --- | --- | --- |
| clinical003 patient/control counts | 5,15; 2,3 | 6,14; 1,3 |
| clinical008 primary safety endpoint | 8,50; 2 (partial) | 2,35; 2 |
| clinical009 whole-study stopping rule | 40; none | 40,57; none |
| clinical013 minimum age | none in 60; none | 25; none |

These diagnostics fetched 60 candidates but reranked only the first 20; they do not prove an improvement. Details of baseline failures are in `docs/clinical-retrieval-failures.json`.

Further proposed upgrades, not implemented:
- Hybrid lexical BM25 plus dense retrieval, reciprocal rank fusion, then reranking; verify supported Qdrant local/server APIs first.
- Remove repeated headers, footers and TOC noise; section-aware chunks preserving tables, list context, operators/units; section metadata and soft boosts.
- Test stronger local embeddings/reranker only after source/retrieval fixes. New embedding dimensions require a versioned collection and reembedding; preserve old index.
- Calibrate abstention on development data; cross encoder logits are not calibrated probabilities. Report precision together with coverage.
- Page/quote citations, evidence support/conflict checks, typed numeric facts with exact operators/units/source pages.
- Optimize speed after correctness: model parallel capacity, batching, context, caching and possibly server Qdrant (embedded mode warns above 20k points). Separate cold/warm timings; reject invalid verifier/error benchmarks. No artificial sleeps or stub timing claims.
- Expand to more trials, unscoped questions and hard no-answer controls, obtain independent human review.

## Files to inspect

Core: `backend/app/agents.py`, `main.py`, `workflows.py`, `retrieval.py`, `config.py`; ingestion `clinical_ingest.py`, `corpus.py`, `cloud_budget.py`; downloads `backend/app/data_get/protocols.py`. Frontend `frontend/src/index.tsx`, `styles.css`, webpack and nginx configuration.

Evaluation: `backend/evaluation/benchmark.py`, `claims.py`, `judgments.py`, `clinical_questions.py`, `build_clinical_dataset.py`, `validate_clinical_dataset.py`, datasets and tests.

Reports: `docs/claim-status.json`, `verification.json`, `measured-results.json`, `pdf-ingestion-report.json`, `source-corpus.json`, `clinical-dataset-validation.json`, `clinical-retrieval-benchmark.json`, `clinical-retrieval-failures.json`, `clinical-data-quality-findings.json`, `retrieval-benchmark.json`, `workflow-benchmark*.json`, `hybrid-budget-verification.json`, `llamaparse-integration-verification.json`, `llamaparse-pilot.json`, `implementation-plan.json`.

Persistent data: `data/qdrant`, `data/protocols`, `data/llamaparse-usage.sqlite3`, `data/pdf-ingestion-before-cloud.json`, `data/hybrid-ingestion-report.json`, `data/llamaparse-pilot.json`, `data/eval-source-snapshot.json`, `data/eval-original-pages.json`, `data/eval-review-pool.json`. Some older ingestion reports predate the cloud update; prefer current docs report.

Temporary `/private/tmp/finalize_clinical_labels.py` assembled final labels, and `/private/tmp/clinical-eval-twb-stop-rule.png` displayed the PDF operator. Temporary files are not required to run the frozen dataset; final annotations and original PDFs are saved in the repository/data.

## Environment and commands

Use `backend/.venv` (Python 3.11); system Python is 3.9. Python 3.11 binary: `/Users/aditisharma/.local/bin/python3.11`. Existing `backend/venv` is a historical tracked Windows environment; do not modify/delete it. Node dependencies are installed. Model weights are cached in `.cache/huggingface`.

From repository root:
```sh
backend/.venv/bin/python -m pytest -q backend/tests
npm --prefix frontend run build
backend/.venv/bin/python -m pip check
backend/.venv/bin/python -m compileall -q backend/app backend/evaluation
docker compose config --quiet
git diff --check
```

From `backend` (settings .env loading depends on working directory):
```sh
export QDRANT_PATH=../data/qdrant
export HF_HOME=../.cache/huggingface
export HF_HUB_OFFLINE=1
.venv/bin/python -m evaluation.validate_clinical_dataset
.venv/bin/python -m evaluation.benchmark retrieval --dataset evaluation/datasets/clinical-trial-passages-v1.json --rounds 3 --output ../docs/clinical-retrieval-benchmark.json
.venv/bin/python -m evaluation.claims --reports ../docs --output ../docs/claim-status.json
```
Do not overwrite baseline reports when experimenting; use new versioned paths. Run local Qdrant users sequentially: app, ingestion, benchmark and validator cannot open the same persistent path in separate processes simultaneously (portalocker AlreadyLocked). Stop the owning process safely rather than deleting locks.

Local app from backend: set above paths, `LLM_MODEL=llama3:latest`, `VLLM_URL=http://localhost:11434/v1`, then `.venv/bin/python -m uvicorn app.main:app --port 8000`. Frontend: `npm run dev` from frontend, localhost:3000. Check model/server availability first.

Installed at last check: Ollama llama3:latest 8B 4-bit (~4.7 GB), runtime 0.40.16; Apple M5, 16 GB RAM. Default config tinyllama was not installed. `sh backend/scripts/serve_parallel_ollama.sh` starts an isolated four-slot server at 11435 with context 4096; point VLLM_URL there for concurrency experiments. Previous isolated server was stopped. Do not stop the user's original 11434 server. No own long-running jobs remained when handoff began.

PDF download replay (unnecessary while local files exist): `.venv/bin/python -m app.data_get.protocols --directory ../data/protocols --from-manifest ../docs/source-corpus.json` from backend. Do not redownload/reparse/reembed everything unnecessarily.

## Preservation and working tree

No commit, push or PR was made. Many tracked files are modified and new code/reports are untracked. `git diff` alone would omit new files. Do not reset/clean the working tree. `output/` and `tmp/` are unrelated existing work (including an interview study guide); preserve them and do not treat them as project changes.

`.handoff/` holds a source/data snapshot and tracked patch created for this handoff. It excludes the real `.env`, Git metadata, Python environments, node_modules, model cache, generated frontend dist, unrelated output/tmp, and itself. Existing `.env` stays in place; clearing chat does not erase project files. Cached models/dependencies also remain in place but are not duplicated in the backup. Preserve both original data and ledger. Read `.handoff/README.txt` and archive manifest before any restore; restore into a separate directory for comparison, never blindly overwrite newer work.

A new chat has no guaranteed automatic memory. Ask it to read this handoff explicitly. This checkpoint records prior observed results; check current files/processes before acting because the user may make subsequent edits.


## V2 continuation completed after resume

Approved steps 1–5 (source repair and first dense retrieval grid) have now run.
Read `docs/retrieval-upgrade-v2.md`, `docs/source-repair-v2.json`,
`docs/retrieval-setting-freeze-v2.json`, `docs/heldout-retrieval-v2.json`,
and `docs/upgrade-validation-v2.json` for current evidence.

Baseline `.handoff` archive checksum was verified. Baseline Qdrant files,
v1/frozen JSON datasets, ledger/cache, and baseline clinical reports remain
unchanged. The dataset README now documents v2. The real `.env` was not edited.
No cloud uploads, billing activation, or LLM inference occurred. Upload budget
remains zero; the original ledger still records 20 reserved pages/four documents.

`data/qdrant-repaired-v2` is a separate copied index, same collection name,
45,946 points. The affected source's 51 cloud chunks were quarantined in
`data/source-quarantine-v2.json` and replaced with 29 local PDF chunks with
versioned IDs. Original PDF identity and physical pages remain traceable.
Raw cloud cache remains in the unchanged original ledger. The baseline index
still has the discrepant text; use the separate repaired path for the experiment.
Other cloud sources were not audited in this turn.

New setting `RETRIEVAL_STRIP_NCT` strips identifiers only from embedding/reranker
text. Exact filtering still uses the original query; default is false. Default
candidate count remains 20. Selected experimental setting is 60/true, frozen
before heldout evaluation. On the same repaired corpus, development P@5:
20/false 30.00%, 20/true 31.67%, 60/false 35.00%, 60/true 38.33%.
Selected uncached median ~958 ms vs ~440 ms for 20/false; quality improved at
higher latency. Selected development Hit@1 75%, Hit@5 91.67%, strict P@5 33.33%.
Heldout P@5 60.00%, strict P@5 36.67%, Hit@1/5 100%, MRR 1.0 over 12 answerable
questions; two missing-trial controls empty. These remain small AI-reviewed
trial-scoped evaluations. 95% precision and 2x processing remain unsupported.

`clinical-trial-passages-v2.json` retains unchanged labels and adds 49 shuffled
new development judgments after original-PDF checks. The separate
`clinical-trial-passages-v2-heldout-pooled.json` adds eight reviewed heldout
judgments without changing development examples. Both preserve frozen questions.
An initial heldout evaluation correctly rejected new unjudged passages; scores
were computed only after review with settings unchanged.

New local tools: `evaluation.upgrade_retrieval` (prepare/repair/collect),
`evaluation.compare_retrieval` (development grid, refuses existing freeze),
`evaluation.evaluate_frozen` (heldout pool/evaluation),
`evaluation.validate_upgrade` (archive, baseline, ledger, source and labels).
Do not delete the freeze to retune after seeing heldout. New experiments need
new versioned paths and development-only selection. Commands still require
sequential ownership of embedded Qdrant. No long-running job should remain.

Next optional research: audit other cloud documents, lexical+dense fusion and
section-aware chunks; stopping-rule and some top-one misses remain. Those further
proposals were not implemented. Do not overwrite v1 or v2 reports for new work.

Final v2 verification: 46 backend tests passed (0.78 seconds), frontend production
build, pip check, compileall, Compose configuration, diff whitespace, and
`evaluation.validate_upgrade` passed. Validator checked all 57 new review
passages against original PDF text, both successor datasets, 29 repaired chunks,
and byte identity of baseline index/ledger/datasets/reports against the archive.
See `docs/verification-v2.json`. No long-running jobs remain.


## V3 continuation — latest state

User authorized further work toward all original resume targets. Read
`docs/engineering-results-v3.md` and `docs/resume-evidence-v3.md` first.

Implemented BM25+dense reciprocal-rank fusion, trial-scoped exact vector cache,
TOC filtering, explicit CPU/MPS selection, grouped citation validation, JSON Schema
answer/citation output, and physical-page PDF links/excerpts. Ingestion now removes
older versioned IDs when replacing a canonical source. Frontend displays source
excerpts and page links. `BACKEND_URL` can override the development proxy target.

The separate `data/qdrant-v3` index has 150 PDFs / 10,775 pages / 45,925 chunks.
All four original cloud results are preserved; the three remaining unverified
cloud sources were replaced locally in v3. Original v1/v2 indexes and JSON datasets,
reports, PDF files and the 20-page cloud ledger remain unchanged. No additional
cloud upload, paid billing activation, key exposure, commit or push occurred.
`.handoff/source-before-v3.tar.gz` preserves pre-v3 source/reports without .env;
`data/pre-v3-preservation.json` records their original hashes.

Development selection: hybrid60, strip NCT=true, local exact=true, TOC filter=true.
P@5 41.67%, Hit@1 83.33%. Freeze: `docs/retrieval-freeze-v3.json`.
Fresh evaluation: four additional trials sampled with seed 2028, excluding the
previous eight trials. Twelve questions and 13 PDF quotes frozen before retrieval.
60 shuffled passage judgments checked against originals. P@5 56.67%, strict P@5
48.33%, first passage grade 2 on all twelve. AI labels, not independent human or
clinician review. No fresh semantic negative controls. Do not tune on these results.

Uncached paired latency: 470.19 ms CPU dense20/original query vs 278.94 ms MPS
hybrid60/stripped query; 40.676% reduction over the same 12 development questions
and corpus, three rounds, no result cache. Cold-index times reported separately.
Final real workflow: `docs/workflow-benchmark-v3-structured.json`, 2.171× median
speedup across three four-question comparisons; all four answers passed the
verifier in every batch. Same graph, model, queries and token budget in both modes.
Earlier 1.97× and 2.28× runs are retained; the latter had two abstentions per batch.
The final 2.17× profile fixes citation-format failures with integer-ID JSON Schema.
Malformed/all-abstention diagnostic runs were rejected, not used as evidence.

Native HTTP/WebSocket checks and the real frontend asset/proxy/WebSocket path
passed. Source excerpts, page links and all three agents' start/completion events
were checked. Browser visual rendering and Docker deployment were not verified;
Docker daemon was unavailable. 62 backend tests, frontend build, pip check,
compileall, Compose configuration and whitespace checks passed.
`docs/verification-v3.json` is the acceptance report. `docs/claim-status-v3.json`
intentionally reports 95% P@5 unsupported; the claim auditor exits 1 for that reason.
Do not replace P@5 with top-one relevance to claim a general 95% precision result.

Canonical startup from root, separate terminals:
`sh backend/scripts/serve_parallel_ollama.sh`,
`sh backend/scripts/run_v3.sh serve`, `npm --prefix frontend run dev`.
The profile uses local llama3:latest on 11435, cached models, MPS, and v3 index.
Keep uploads disabled. Stop index owners before benchmarks; never delete locks.
The existing default Ollama endpoint 11434 belongs to the user; do not stop it.
Further accuracy work needs new development experiments and another fresh heldout
set, plus independent review. Section-aware rechunking/stronger models were not
implemented; the development whole-study stopping-rule query still misses.

Final cleanup: temporary Ollama process 9780 on 11435 was stopped after all
checks. Temporary uvicorn/webpack servers shut down in their test cleanup.
No owned long-running jobs remain. Original default Ollama server was not stopped.
Latest test run: 62 passed in 0.84 seconds. Frontend production build passed.
`run_v3.sh verify` rechecks stored evidence/corpus and intentionally exits 1 at
the claim audit while 95% P@5 remains unestablished. It does not rerun or overwrite
immutable live/benchmark reports.


## V4/v4b section-chunking experiment — latest continuation

User approved section-aware chunking plus a development-only comparison. Implemented
`backend/app/ingestion/sections.py` and opt-in `sections-v4` / `sections-v4b`
strategies in `index_protocol_markdown`. Default fixed chunking and the canonical
v3 startup profile remain unchanged. Read `docs/section-chunking-results-v4.md`.

Two copied indexes: `data/qdrant-v4-sections` (46,042 points) and
`data/qdrant-v4b-sections` (46,164 points). Only the four development PDFs were
re-chunked; all 45,406 points belonging to the other 146 documents have identical
IDs/payload fingerprints to v3. Source IDs remain original PDF hashes; new point
IDs include the strategy version. Chunk payloads include original-page source
spans, body page, heading page, contributing pages and split-boundary flags.

Initial v4: P@5 41.67%, strict P@5 30%, Hit@1 66.67%, Hit@5 83.33%.
A bounded v4b refinement improves heading/context/packing rules and merges short
sibling sections; P@5 40%, strict P@5 33.33%, Hit@1 75%, Hit@5 91.67%.
Baseline v3 rerun: P@5 41.67%, strict P@5 36.67%, Hit@1 83.33%, Hit@5 91.67%.
CPU uncached medians: baseline 627.47 ms, initial 625.69 ms, refined 580.15 ms.
Both timing arms used the same models, frozen v3 retrieval settings and CPU/four
threads, three rounds. These are not new CPU/MPS or workflow-speed measurements.

Decision: **retain v3**, no production promotion. The primary-safety-endpoint
first result improves under v4b, but minimum-age and ABI-interval first results
regress. Whole-study stopping-rule retrieval remains a miss. No existing heldout
or fresh test questions were retrieved. The 95% precision claim remains unsupported.

64 initial question/passage pairs were explicitly AI-reviewed against original
PDFs. Refined labels contain 38 new reviews and 25 exact question/source/content/
page-provenance reuses. New datasets are `clinical-trial-passages-v4-development.json`
and `clinical-trial-passages-v4b-development.json`; old annotations remain intact.
All 20 development PDF reference spans are retained. Validator checked 1,748
source spans for v4 and 1,830 for v4b. Labels remain AI-reviewed, not independent
human/clinician validation. Page boundaries stay hard; native complex-table/OCR
reconstruction is not implemented.

Tools: `evaluation.sections_v4 --revision v4|v4b prepare|pool|baseline|score|validate`.
Set QDRANT_PATH to the corresponding isolated index; use CPU, cached models,
HF_HUB_OFFLINE=1 and LLAMA_CLOUD_PAGE_BUDGET=0. Embedded users run sequentially.
Reports refuse overwrites; further experiments need new versioned paths.
`.handoff/source-before-v4.tar.gz` and `source-before-v4b.tar.gz` preserve code and
reports; `data/pre-v4-preservation.json` / `pre-v4b-preservation.json` record hashes.
The real .env was not copied or changed. The original ledger remains unchanged;
no cloud upload, paid activation, model download, LLM call, commit or push occurred.
80 backend tests, compileall and diff whitespace checks passed. No jobs remain.


## V5 stopping point — source fidelity and resumable local workflows (2026-12-06)

The user approved the next improvements after the earlier commit/push. Implemented the first two recommended priorities: structured source fidelity checks and durable/resumable runs. The three-agent graph is unchanged. Evidence mode defaults OFF to preserve baseline behavior; `backend/scripts/run_v5.sh` explicitly enables it using the v3 retrieval index and local isolated Llama3 endpoint. Main API now uses native SQLite checkpoints by default. No automatic commit/push of v5 was performed.

Read `docs/engineering-results-v5.md` for setup, capabilities, API and limitations; `docs/verification-v5.json` for executable proof; `docs/runtime-evidence-v5.json` for the real local-model/proxy check. Tests: 113 passing; frontend build, pip check, compile and whitespace checks pass. Native restart tests interrupt analysis/verification and prove completed nodes are reused. Competing-runner and expired-live-lease tests enforce execution locking. Token, quota, deletion/reuse, batch capability and review tests pass. Review annotations cannot approve an unsupported answer.

The real local model abstained on the known development age question because its numeric claim declarations failed the deterministic checks. Do not describe this as improved accuracy. Evidence mode needs a frozen coverage evaluation and independent clinical assessment. Browser rendering/interaction was not automated. Numeric grammar is bounded, and semantic verification is still the same LLM. In-flight stages can repeat after a crash; SQLite/OS locks are single-host, not distributed HA.

Preserved `.handoff/source-before-v5.tar.gz` and `data/pre-v5-preservation.json`. The validator confirms 112 prior artifacts unchanged, including all prior indexes, evaluation datasets/reports, ingestion code and the cloud ledger. Budget stays zero; lifetime ledger stays 20 reserved pages / four historical documents. Never modify the real `.env`, delete/reset the ledger, or stop the user's original Ollama server on 11434.

New runtime state is separate: `data/workflow-runs-v5.sqlite3` and `data/run-locks-v5/`. Default maximum history 256; owned inactive runs can be deleted via API/UI. Keep the database/sidecars for restart. A lost run capability cannot be recovered by listing history. Batch clients receive handles too. Existing `output/` and `tmp/` remain unrelated/untracked.

The broader regression evaluation/observability/native Qdrant hybrid/protocol comparison/MCP recommendations were not implemented in this scoped v5 turn. Preserve existing honest metric claims: 95% precision is unestablished; the v3 speed/latency results are historical and are not automatically v5 benchmarks.

Final v5 cleanup: the temporary local Ollama 11435 server and integration API/frontend processes were stopped. The original server on 11434 was untouched. No long-running jobs from this turn remain.

## Publication update — 6 December 2026

Added `IMPLEMENTATION.md` as the maintained whole-project record: architecture, component map, v1–v5 decisions, API, startup, verification, honest metrics, preservation/spending rules and remaining work. README links it. The user explicitly authorized committing/pushing all clinical-project changes. Unrelated interview-guide artifacts in `output/` and `tmp/`, ignored datasets/databases/caches, archives and secrets stay local. Git history records the publication commit.


## Interview readiness audit — 6 December 2026

User requested comprehensive testing, vulnerability/implementation review and comparison with the submitted interview description. Source code was reviewed without fixes. Read `docs/interview-readiness-v5.md` (30 interview Q&A, readiness assessment, prioritized findings) and `docs/interview-audit-v5.json` (fresh evidence). `IMPLEMENTATION.md` links the audit.

Fresh checks: 113 backend tests, frontend production build, pip check, compile, Compose syntax; 150 original PDF hashes and page counts match / 10,775 pages. Four real development-question workflows per profile: v3 4/4 verifier-supported; v5 0/4, all abstained due to numeric/structured claim failures. Real socket disconnect/reconnect passed in both. No new precision/speed estimate or independent clinical validation. Original 112 protected artifacts and cloud ledger unchanged; uploads zero.

Unfixed findings: negated inequalities parse backwards (`no more than 18 years` becomes `>18` and the literal checker accepts the opposite-bound claim); unsupported `mg/kg/week` is truncated to `mg/kg`; nginx lacks `/runs`; Docker evidence manifest lookup `/docs` conflicts with `/reports` mount; anonymous global run quota is exhaustible (isolated capacity-three test returns 201/201/201/429); 4,131 virtual-environment files remain tracked in Git. npm reports four dev-tree affected packages (one critical, one high, two moderate), none production-only; OSV reports no matches for 135 pinned Python packages. Do not blindly force dependency updates. CodeRabbit CLI unavailable; no CodeRabbit review ran. Docker daemon unavailable after host check; container runtime and browser interaction remain unverified.

Temporary audit scripts are under `/private/tmp`; raw new results in `data/interview-*-v5.json` are local/ignored, with shareable non-secret evidence in the new docs JSON. The temporary Ollama 11435, API and frontend processes were stopped; 11434 untouched. Review documentation is saved locally, not committed/pushed. Next work should fix the listed issues with targeted regressions, retain baseline/spend controls, then rerun affected integration tests before changing the readiness assessment.


## V6 repair stopping point — 6 December 2026

User authorized fixing the interview audit findings. Read `docs/engineering-results-v6.md`, `docs/verification-v6.json`, `docs/runtime-evidence-v6.json` and `docs/deployment-verification-v6.json`. Current demo: `backend/scripts/run_v6.sh`, with v3 corpus/three agents/zero cloud uploads, isolated local Ollama 11435 and new workflow-runs-v6.sqlite3. Never modify the original ledger or real .env; original 11434 server untouched.

Fixed negation bounds, age suffixes, unsupported unit-prefix matches, identifier-as-number handling, and false conflicts between distinct units/complementary bounds. Model now supplies only answer/citation JSON; source records and numeric declarations are derived in code from cited passages that also match pinned original PDF pages. Semantic verification still required. Population/field are not medically inferred. Long joined chunks support bullet spans. Original-PDF paths are configurable and match Compose mounts. Nginx proxies exact /runs and descendants; real nginx container → host API/native graph fixture passed all owned routes and WebSocket replay.

Admission: no configured key permits work creation only for direct loopback peers. Configured API_ACCESS_KEY required for HTTP create/batch and new WS queries; owned operations still use separate run capabilities. UI server key is memory-only. Reverse proxies/containers require the configured key. Shared admission is not full multi-tenant auth or per-user quotas. Updated webpack-dev-server6.1/CLI6, Node>=22.15, localhost dev bind, migrated pathFilter, pinned tested nginx digest. npm advisory count zero. Untracked 4,131 backend/venv files using --cached, local files preserved; ignore output/tmp.

146 backend tests, frontend build, pip check, compile, Compose syntax and staged/unstaged whitespace passed. Prior 112 baseline artifacts and all pre-v6 report hashes unchanged. Local final model check: 4/4 existing development questions supported with passing literal checks; intermediate failed reports retained. No new accuracy/speed benchmark and no independent clinical validation; 95% precision still unestablished. Full backend/Qdrant container runtime and browser rendering remain unverified.

Changes/cleanup are local and not automatically committed/pushed. The Git index contains only legacy-environment removals; other upgrades/docs still need staging for publication. Old unfinished v5 checkpoints cannot resume under the new v6 profile fingerprint; keep old state/archive rather than reset it. Snapshot `.handoff/source-before-v6.tar.gz`; report hashes `data/pre-v6-preservation.json`. Future work: broader frozen v6 coverage/error evaluation, independent labels, browser/full-Compose checks, stronger identity/tenant/admission limits as needed. Do not tune on heldout/fresh labels or claim the final four development examples establish general accuracy.

Final v6 cleanup: temporary local Ollama 11435, API/frontend processes and the nginx test container were stopped/removed. Docker Desktop, started only for this test, was stopped after confirming no containers remained. Original Ollama 11434 was untouched. Final source fingerprints and changed-file credential-pattern scan passed.


## Full project documentation and metrics inventory — 6 December 2026

User requested all metrics and a full Markdown project explanation. Added root `PROJECT_DETAILS.md`, expanding current implementation with algorithms, schemas, request/state lifecycle, security, deployment, failure handling, setup, version history, limitations and interview guidance. Linked from README/IMPLEMENTATION. Consolidated measurements in `docs/metrics-inventory-v6.md` / `.json`, generated by `backend/evaluation/metrics_v6.py`. Existing benchmark reports were read only and unchanged; no model calls/cloud spending occurred for this documentation task.

Inventory retains fresh historical v3 P@5 56.67%, strict48.33%, Hit1/Hit5 12/12, MRR1, uncached p50 231.35ms/p95 300.52ms; separate comparison40.68% reduction and workflow2.171×. Newly calculated pool-relative recall100%, macro retrievalF170.14%, NDCG0.9647 are diagnostics from incomplete judgment pools, not true corpus recall, answer accuracy, answerF1 or substitutes for95%precision. V6 stage timing medians are observations from four development cases, not controlled end-to-end latency. Accuracy/hallucination/clinical safety/production capacity remain unmeasured. Formula sanity checks and dataset/ranking label/hash checks passed. Documentation is local/unpublished.


## V7 evaluation follow-up — 6 December 2026

User supplied precision-improvement priorities with one-factor experiments and separate frozen evaluation. Completed metric additions and the first cached-model experiment only. Read `docs/retrieval-roadmap-v7.md`, `docs/precision-cutoffs-v7.json`, `docs/candidate-experiment-v7.json`. Existing frozen fresh rankings yield P1 100%, P3 75%, P5 56.67%; strict1 100%, strict3 63.89%, strict5 48.33%. These are derived old-ranking metrics, not newly improved retrieval or answer accuracy. Do not substitute P1 for95%P5 or publish internal development scores as final tests.

New `evaluation.retrieval_v7` has recorded/pool/score actions; `evaluation.review_v7` has draft/agreement/freeze. Development60vs100 (same cached models, no result cache, 3 rounds) produced identical ordered top-five lists for every development query. Keep60 unchanged; no stronger-model download/cloud/model calls or production changes. Raw rankings and blank blind review sheets under data/retrieval-v7. Only first scope was warmed, so don't claim fair latency improvements.

Draft150question pack under data/benchmark-v7/questions-draft.json:50development/10trials +100test/20disjointtrials, excluding prior labeled trials. All are template drafts needing original-source review, reference answers/pages/quotes, confirmed hard negatives, two independent human reviewers and freeze. No proposed test questions retrieved. User was asynchronously asked about available independent reviewers; no response had arrived at record time. Do not treat draft counts as a completed/independent benchmark.

Review tooling rejects missing/duplicate grades/rationales, mismatched pools and unadjudicated disagreements. Quadratic weighted kappa uses raw independent reviews (undefined for constant identical labels); separate adjudication preserves raw agreement. Negative controls are excluded from answerable precision averages. Freeze requires independent-human metadata, correct original-PDF evidence and split/count/negative gates; metadata is not identity authentication. New CSV exports escape spreadsheet formulas. 155 backend tests pass, including9 new metric/review tests. Old artifacts/spend caps preserved; source tree remains unpublished with earlier v6 cleanup staged. Next: arrange reviews; then a pinned stronger reranker as a separate experiment, not a simultaneous embeddings/chunking change.


## V8 benchmark-first hold — 6 December 2026

User requires finishing/source-verifying benchmark and two independent reviewers before tuning; allows30–50development starting point. No model/retrieval/tuning calls performed this turn. Read docs/benchmark-review-instructions-v8.md and benchmark-source-audit-v8.json. Prepared50development source records across10trials:40answerable candidates with checked original quotes and10hard-negative proposals with source context but unconfirmed answerability/absence. All50literal page anchors verified against pinned original PDFs.100test questions remain unfinished and must not be called source-verified/frozen. Source candidates/page caches extracted for30trials under data/benchmark-v8, but cache extraction is not semantic verification.

New evaluation.benchmark_v8 audit/export/freeze checks actual supplied review files, not just reviewer IDs on a pack. Blinded blank forms and source packet copied to docs/benchmark-reviewer-a-v8.csv, reviewer-b-v8.csv, benchmark-development-source-pack-v8.json. Forms bind packhash, require two distinct independent_human identities, accepted questions, own answer/answerability/rationale, exact source evidence and full-protocol declaration for negatives. Reference/answerability disagreements need separate adjudication; raw agreement retained. Dev-only freeze30–50questions with>=5confirmed negatives, fullfreeze150with50dev100testand>=5/10negatives. Frozen output nooverwrite. Metadata is reviewer attestation, not identity authentication.

Actual freeze attempt with blank forms refused: Independent human reviewer declaration required. No frozen files created. Two human reviewers are not available/identified in session; user was asynchronously asked for reviewer identities/arrangements, no reply at record time. Never fabricate peer reviews, substitute AI labels for independent human labels, or force freeze. NCT04738591 PDF says automatically translated: flag source-language concern. Complete remaining100test source authoring and human review before claiming full benchmark. After allowed dev-only freeze, first experiment remains pinned reranker swap, followed by dev-only threshold; embeddings only separate versioned collection after plateau; query/chunking last.

163 backend tests pass,8new benchmark-gate regressions. Original source files, corpus/indexes, prior reports and cloudledger intact; budget0. New docs/code are local/unpublished. No application changes or production promotion this turn.
