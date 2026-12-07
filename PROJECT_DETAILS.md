# Autonomous Clinical Trial Analyst — Full Project Details

Last updated: 6 December 2026. This document describes the complete project through v6, including implementation, measured results and limitations. Update this file whenever behavior, setup, verification, measured claims or remaining work changes. Keep historical reports immutable and link new evidence. Use [PROJECT_HANDOFF.md](PROJECT_HANDOFF.md) for chronological investigation notes and continuation details; its older sections describe historical states.


## Current benchmark gate (v8)

No tuning is in progress. The [benchmark review instructions and files](docs/benchmark-review-instructions-v8.md) describe the first50 development items with exact original-source anchors, the remaining100 test authoring tasks, and the requirement for two actual independent human reviews. Forty development answers have source-backed candidates; ten proposed negatives still require scope/absence confirmation. Blank forms were rejected by the freeze command, and no benchmark was frozen. Existing quality measurements remain historical; no new quality result is claimed.

## V7 evaluation follow-up

The production application remains v6. New [controlled precision tooling](docs/retrieval-roadmap-v7.md) adds historical frozen-ranking P@1/P@3/P@5: 100% / 75% / 56.67% on the same 12 AI-reviewed fresh questions. The development-only 60-vs-100 candidate experiment left ordered top-five lists unchanged, so 60 remains selected. A 150-question draft pack (50 development, 100 test; 30 disjoint trials) and independent blind-review/agreement/adjudication tools are prepared. The pack is not frozen or scored; independent source review is pending. No production model or corpus was changed, and the 95% precision claim remains unsupported.

## Document map

- Purpose, current state and architecture
- Component/file map and upgrade history
- Evidence verification, persistence and API behavior
- Setup, measured results, preservation and remaining work
- Detailed algorithms, data contracts, security and failure behavior
- Consolidated metrics and interview explanation

## Purpose and scope

Clinical protocol PDFs distribute inclusion criteria, intervention schedules, thresholds, endpoints and safety rules across many pages. This application helps a researcher ask a trial-scoped question, retrieve relevant protocol passages and obtain a cited answer or an explicit abstention. The intended output is an auditable research aid, not medical advice or a validated clinical decision.

The implemented form of “agentic RAG” is a controlled three-node graph with role-specific retrieval, analysis and verification stages. It does not implement an open-ended autonomous planner, arbitrary tool execution or negotiation between independent models. That narrower design makes dependencies, state and failure handling easier to inspect.

## Latest fixes and readiness

The [v6 repair report](docs/engineering-results-v6.md) supersedes the open-issue status in the historical [v5 interview audit](docs/interview-readiness-v5.md). Numeric negation/unit bugs, source-span extraction, false conflicts, nginx run routing, configurable original-source paths, remote admission, frontend dependency advisories and tracked-environment cleanup have been addressed. The [v6 acceptance report](docs/verification-v6.json) records 146 passing tests. The [final local model check](docs/runtime-evidence-v6.json) passed source/numeric checks and the verifier for four development questions; this is not a general accuracy estimate. An [actual nginx integration test](docs/deployment-verification-v6.json) also passed. The maintained interview guide remains useful, but its listed defects describe the pre-v6 audited commit. The 95% precision claim is still unsupported.

## Current state

The application runs three LangGraph agents behind FastAPI, retrieves public clinical protocol evidence from Qdrant, uses a local OpenAI-compatible Ollama endpoint for analysis/verification, and streams progress to React over WebSockets. Independent questions run concurrently. The selected retrieval profile is v3; the newest opt-in application profile is v6, which adds original-source fidelity checks and durable runs.

The project contains 150 distinct public protocol PDFs, 10,775 physical pages and 45,925 chunks in the canonical v3 index. The manifest [docs/source-corpus.json](docs/source-corpus.json) pins original URLs, hashes and page counts. Downloaded PDFs, vector indexes, model caches, runtime databases and private environment files remain local and gitignored; a Git clone alone does not include the prepared corpus or cached models.

## Architecture and execution

```text
React UI / batch client
    │ HTTP run creation and token-protected operations
    │ WebSocket replay and live lifecycle events
FastAPI → bounded workflow runner → local SQLite registry + LangGraph checkpoints
    │
RetrievalAgent → AnalysisAgent → VerificationAgent → answer or abstention
    │                  │                 │
Qdrant + BM25      local Ollama      source fidelity checks (v5 opt-in)
+ cross-encoder                      + local Ollama verifier
    ↑
Public PDF/JSON ingestion → local pypdf or optional capped LlamaParse
    → versioned chunks → batched embeddings → index
```

There are exactly three agent nodes. Dependencies within one question run sequentially. A shared semaphore bounds overlapping independent questions (default four), rather than running dependent stages simultaneously.

| Component | Implementation and behavior |
| --- | --- |
| Configuration | `backend/app/config.py`: typed settings, baseline defaults, opt-in retrieval/evidence flags, bounded concurrency and budgets |
| Retrieval | `backend/app/retrieval.py`, `hybrid.py`: normalized 384-dimensional MiniLM embeddings; Qdrant; exact NCT metadata filters; optional NCT stripping for semantic queries; BM25/dense reciprocal-rank fusion; cross-encoder reranking; noise filtering |
| Cache | Bounded TTL query-result cache with copy isolation and same-process ingestion invalidation; local scoped vectors/postings cache for hybrid retrieval |
| Agents | `backend/app/agents.py`: retrieval context, structured analysis, citation validation, JSON verifier, failure/insufficient-evidence abstentions and lifecycle timings |
| Source provenance | `backend/app/citations.py`: stable source/point IDs, original excerpts, physical PDF pages and public PDF links |
| Ingestion | `backend/app/ingestion/`: concurrent independent parsing, local fallback, stable/versioned chunk IDs, batched embeddings and removal of stale chunks on reingestion |
| Budget guard | `backend/app/ingestion/cloud_budget.py`: reservations before upload, no automatic reset, failed/uncertain attempts remain reserved, duplicate upload retry guard and cached successful results |
| API and runner | `backend/app/main.py`, `workflows.py`: HTTP, batch, WebSocket, validation, origin checks and shared bounded execution |
| Durable runs | `backend/app/runs.py`, `persistent.py`: native SQLite checkpoints, capability ownership, event replay, execution locks, leases, profile fingerprint, bounded history and deletion |
| Evidence mode | `backend/app/evidence.py`: typed claims; original-PDF checksum, quote and page checks; bounded numeric checks; potential-conflict flags |
| UI | `frontend/src/index.tsx`: questions/results, sources, live traces, saved run handles/cursors, reconnect/replay, resume, review and deletion |
| Evaluation | `backend/evaluation/`: frozen question sets, versioned pooled judgments, source audits, retrieval comparisons, latency/workflow experiments and acceptance validators |

Models: `sentence-transformers/all-MiniLM-L6-v2`, `cross-encoder/ms-marco-MiniLM-L-6-v2`, and local `llama3:latest` in the explicit v3/v5 profiles. Baseline configuration still names `tinyllama`; do not confuse defaults with the tested profile. Python dependencies and the frontend lockfile are committed.

## Upgrade history and decisions

| Stage | Implemented work and decision | Evidence |
| --- | --- | --- |
| Initial system | Three-agent grounded RAG, actual PDF corpus, capped cloud sample, concurrent runner, streaming UI, evaluation and local/Docker configuration | [Initial verification](docs/verification.json), [clinical baseline](docs/clinical-retrieval-benchmark.json), [cloud pilot](docs/llamaparse-pilot.json) |
| v2 | Preserved original index; repaired source text from original PDFs; versioned affected annotations; compared candidate counts/NCT stripping on development questions; froze settings before heldout scoring | [Retrieval upgrade](docs/retrieval-upgrade-v2.md), [source repair](docs/source-repair-v2.json), [verification](docs/verification-v2.json) |
| v3 — selected retrieval | Original-PDF local extraction across the canonical corpus; hybrid retrieval, exact NCT scope, 60 candidates, cross-encoder top five, noise filtering, cached local vectors, MPS profile, schema-constrained answers and PDF citations; local runtime and frontend proxy checks | [Engineering results](docs/engineering-results-v3.md), [retrieval freeze](docs/retrieval-freeze-v3.json), [verification](docs/verification-v3.json) |
| v4 / v4b — experimental only | Section-aware chunks with page/source spans on copied indexes; only four development PDFs rechunked. Quality regressed on key development metrics, so neither variant replaced v3 | [Experiment and decision](docs/section-chunking-results-v4.md), [v4 verification](docs/verification-v4.json), [v4b verification](docs/verification-v4b.json) |
| v5 — opt-in evidence profile | Original-source fidelity checks and durable/reconnectable workflows, preserving three agents and v3 retrieval; new tests and local-model integration proof | [Engineering results](docs/engineering-results-v5.md), [verification](docs/verification-v5.json), [local runtime evidence](docs/runtime-evidence-v5.json) |
| v6 — audit fixes | Deterministic original-source span extraction; repaired numeric/conflict handling; remote admission; tested nginx routes; configurable source paths; upgraded frontend tooling; untracked legacy environment | [Repair results](docs/engineering-results-v6.md), [verification](docs/verification-v6.json), [model check](docs/runtime-evidence-v6.json), [nginx test](docs/deployment-verification-v6.json) |

The earlier implementation was published in commit `8f00716`. The v5 publication includes this maintained record and the associated code, tests and reports. Use Git history for the exact publication commit.

## Evidence and persistence details (v6)

Evidence mode derives up to 12 typed source records in code from cited retrieved passages and original PDF pages. The model supplies answer/citation JSON; it no longer supplies trusted numeric declarations or quote/page selections. Quotes must occur in both retrieved text and the pinned original page, with Unicode/whitespace/case normalization. Recognized answer quantities must agree with parsed quoted values/operators/units. Unknown glyphs, unhandled negations and unsupported compound units require review. Machine-generated scope is source/page provenance, with clinical population and field left uninferred. Conflicts compare matching supplied scopes, units and operators; this is not exhaustive clinical contradiction detection.

Literal checks do not replace semantic verification. Passing claims still need the existing LLM verifier and valid citations. Failing checks withhold the answer. Review acknowledgements/rejections record a disposition and cannot approve an unsupported answer. These checks are not independent clinical validation, unit conversion or exhaustive contradiction detection.

Native `AsyncSqliteSaver` uses a restricted serializer with pickle fallback disabled. Completed nodes commit synchronously and survive restarts. An unfinished node can repeat after interruption. Socket disconnects stop delivery, not the background workflow; clients reconnect to saved events and resume unfinished work. A configuration fingerprint blocks incompatible resumes. Per-run OS locks and SQLite leases prevent duplicate execution by competing local workers, including a live worker whose lease has expired. This is a single-host design, not distributed HA.

Random run-specific capability tokens protect access. The registry stores token hashes; the browser saves capabilities and event cursors locally. Default history is 256 runs and 2,000 retained events per run. Capacity rejects new runs rather than deleting old ones. Owned inactive deletion removes registry records and native checkpoints. It is logical deletion, not secure erasure. Clearing browser storage loses its saved run handles. Batch responses also return capabilities so callers can manage their history.

## API

| Route | Purpose |
| --- | --- |
| `GET /health` | Health and agent/concurrency information |
| `POST /analyze/batch` | Bounded concurrent questions; results include owned run handles |
| `POST /runs` | Create a queued run and return its ID/capability |
| `GET /runs/{id}` | Token-protected status/result/review snapshot |
| `POST /runs/{id}/resume` | Resume unfinished stages or retain a completed result |
| `POST /runs/{id}/review` | Record acknowledgement or rejection without overriding the answer |
| `DELETE /runs/{id}` | Delete owned inactive history/checkpoints |
| `/ws/chat/{client_id}` | Live events/replay; attach with `run_id`, `run_token`, `after_event_id` |

Owned HTTP operations use `Authorization: Bearer <token>`. WebSocket tokens travel in attachment messages, not URLs. New direct WebSocket questions remain supported and return a one-time `run` event. HTTP creation lets clients save the handle before starting execution. There is no unauthenticated history-list endpoint.

## Setup and operation

Python 3.11+ and Node 22.15+ are required. Install dependencies using the README setup instructions. The local profile additionally requires prepared v3 data, cached embedding/reranker models and an installed local Ollama model. It does not download or regenerate those assets automatically.

Run each command in a separate terminal from the repository root:

```sh
sh backend/scripts/serve_parallel_ollama.sh
sh backend/scripts/run_v6.sh serve
npm --prefix frontend run dev
```

Open `http://localhost:3000`. V6 selects `data/qdrant-v3`, structured evidence mode, local `llama3:latest` on port 11435, MPS by default and zero cloud-page budget. CPU mode: `INFERENCE_DEVICE=cpu sh backend/scripts/run_v6.sh serve`. The original Ollama server on 11434 remains separate. The real `.env` is not edited by these scripts.

Use `sh backend/scripts/run_v3.sh serve` for the prior retrieval profile with evidence mode off unless explicitly overridden. FastAPI currently uses durable runs for either profile; historical v3 performance measurements predate that persistence change. Native runtime state is `data/workflow-runs-v6.sqlite3` plus SQLite sidecars and `data/run-locks-v5/`; retain it across restarts and never remove active locks to bypass execution ownership.

The repository includes Docker/Compose and nginx configuration. V6 verified the actual nginx container and production assets against the host FastAPI/native-checkpoint graph fixture, including protected creation and WebSocket replay. A full backend/Qdrant Compose build and browser visual interaction remain separate validation tasks. Reverse-proxy or remote work creation requires a privately configured `API_ACCESS_KEY`; enter it in the UI's server-access-key field. Direct loopback demos need no key unless configured. This is shared admission, not tenant/account isolation.

## Verification and honest measurements

Latest v6 acceptance run: **146 backend tests pass**, frontend production build/type checking passes, dependency consistency passes, Python compilation passes and whitespace checks pass. Native checkpoint tests cover interruption after completed stages, application restart, completed replay, competing resumes, expired live leases, token rejection, capacity, deletion before execution, ID reuse, batch ownership and review. Evidence tests include generated original PDFs, checksum/quote/page corruption, numeric mismatch and baseline-context preservation.

The validator confirms **112 prior artifacts unchanged**, including previous indexes, frozen evaluation datasets/reports, ingestion code and the cloud ledger. Run it with:

```sh
sh backend/scripts/run_v6.sh verify
```

The final real v6 smoke test used webpack → FastAPI → persisted LangGraph → local Llama3/MPS and v3 Qdrant. Four development questions passed original-source/numeric checks and the semantic verifier; socket disconnect/replay and wrong-token rejection also passed. Intermediate failed checks are retained in versioned v6 reports. This is integration/development evidence, not a fresh precision or speed benchmark. Browser interaction and rendering were not automated.

| Historical v3 metric | Observed value and scope |
| --- | --- |
| Retrieval latency | 40.68% lower uncached median, 470.2 → 278.9 ms; CPU dense20 versus MPS hybrid60; 12 development questions |
| Concurrent workflow processing | 2.17× median speedup; three comparisons of four local-model questions; four verified answers per batch |
| Fresh retrieval P@5 | 56.67%; strict grade-2 P@5 48.33%; 12 fresh questions across four additional trials |
| Fresh top-one relevance | 12/12 first passages graded direct support in that small AI-reviewed set |
| 95% retrieval precision | **Not established** |

Labels are AI-reviewed, not independently clinician-validated. Questions specify known trials, so results do not establish corpus-wide discovery performance. Keep precision definitions and denominators unchanged. V3 measurements are historical and cannot be presented as fresh v5 benchmarks or proof of the implementation at an earlier resume-submission date.

## Preservation and spending constraints

- Cloud uploads remain disabled: `LLAMA_CLOUD_PAGE_BUDGET=0`.
- Lifetime project ledger remains 20 reserved pages / four completed historical documents, with no automatic reset. Preserve `data/llamaparse-usage.sqlite3`; never delete it to bypass the cap.
- No paid billing activation or new cloud parsing was performed for v5. The ledger is not an account billing-balance statement.
- Preserve all old indexes, source PDFs, raw cloud output, evaluation sets, labels and reports. Original PDFs take precedence over generated parse output; v3 repaired previously unverified cloud text while retaining the audit trail.
- `.handoff/` archives and `data/pre-v*-preservation.json` retain local snapshots/hashes. Never include the real `.env` in Git, reports or archives.
- Unrelated interview-guide output under `output/` and `tmp/` is outside this project publication.

## Remaining work

1. Evaluate v6 evidence-mode coverage, abstention rate and latency on a frozen set; obtain independent clinical annotations before strengthening accuracy claims.
2. Add broader ongoing regression gates and observability with measured cost/latency/quality traces.
3. Evaluate native Qdrant server hybrid retrieval against the current local implementation; promote only with evidence.
4. Explore protocol comparison and optional MCP integration while retaining the three-agent core.
5. Validate browser interactions, the full backend/Qdrant container deployment and future account/tenant controls before offering a public multi-user service. Nginx routing itself was tested in v6.
6. Improve difficult PDF layout/OCR and numeric grammar with versioned evaluation. Do not promote the v4/v4b chunking experiment without resolving its regressions.

These are future items, not implemented capabilities. Keep this section and the linked verification evidence current after each upgrade.


## Detailed repository map

```text
backend/
  app/
    config.py                 Typed environment settings and limits
    main.py                   FastAPI lifecycle, admission, HTTP and WebSocket API
    agents.py                 LangGraph state, three nodes, model prompts and verdicts
    workflows.py              Shared bounded runner; ephemeral and persistent paths
    persistent.py             Native checkpoint execution, replay, leases and locks
    runs.py                   SQLite ownership, registry, events, review and deletion
    retrieval.py              Embedding, Qdrant query, reranking and result cache
    hybrid.py                 Lexical index, local vectors and rank fusion
    evidence.py               Numeric grammar, source-span extraction and fidelity checks
    citations.py              Numbered citations, original excerpts and PDF page links
    ingestion/                Parsing, chunking, embedding/indexing, budget protection
    data_get/                 ClinicalTrials.gov data and bounded PDF downloads
  evaluation/
    datasets/                 Frozen questions and versioned passage judgments
    metrics_v6.py             Consolidated metrics from recorded evidence
    runtime_v6.py             Real local-model and development-proxy checks
    deployment_v6.py          Actual nginx container/API/WebSocket integration
    validate_v6.py            Tests, builds, preservation and cleanup acceptance
  scripts/                    Local profiles and isolated Ollama launcher
  tests/                      Retrieval, ingestion, evidence, budget and recovery tests
frontend/
  src/index.tsx               React chat, evidence, trace, history and reconnect
  src/styles.css              Layout and styling
  webpack.config.js           Local development proxy
  nginx.conf                  Production API/WebSocket reverse proxy
  package-lock.json           Locked JavaScript dependencies
  Dockerfile                  Node build stage and pinned nginx runtime image
docs/                         Versioned experiments, measurements, audits and evidence
PROJECT_DETAILS.md            This full project explanation
IMPLEMENTATION.md             Maintained concise implementation record
PROJECT_HANDOFF.md            Chronological continuation notes
```

Downloaded corpus/models, local database state and archives are intentionally outside Git. The legacy Windows `backend/venv` files have been untracked while preserving local files. `.gitignore` does not retroactively remove committed files; the v6 cleanup explicitly updates the Git index.

## Complete question lifecycle

1. The browser sends `POST /runs` with a question of 1–4,000 characters. Shared admission is checked separately from run ownership.
2. The registry creates a run ID, random capability and queued event in SQLite. Only a SHA-256 of the capability is stored. The browser saves its handle before starting computation.
3. The browser attaches over WebSocket with the ID, capability and last received event cursor. It does not put credentials in the URL.
4. The runner acquires the per-run OS lock and claims a lease. An application-wide semaphore bounds active workflows.
5. LangGraph loads the checkpoint. New work starts with the query; interrupted work resumes its next unfinished node; a completed state can be replayed without repeating agents.
6. Retrieval emits a start event, finds/reranks source passages, records retrieval time and commits its result.
7. Analysis emits events, calls the local model using answer/citation JSON, and, in evidence mode, derives source records from verified original-page spans.
8. Verification applies deterministic fidelity checks before asking the semantic verifier. Invalid evidence, schema, citations or negative verdicts withhold the draft.
9. The registry atomically records the final answer event and done event, retaining sources, timings and verification metadata.
10. The UI displays the response, PDF evidence and trace. Cursor deduplication prevents replayed events from adding duplicate results. Socket loss detaches delivery; background work can finish and later be replayed.

## Ingestion and vector data contracts

The source manifest identifies each original PDF by SHA-256, source URL, relative path, NCT ID and physical page count. A source ID represents the original document; point IDs identify versioned chunks, not whole clinical studies. One study may have more than one protocol document.

A representative chunk payload contains:

```json
{
  "source_id": "<original-pdf-sha256>",
  "nct_id": "NCT01729156",
  "source_file": "<protocol-path>",
  "parser": "pypdf",
  "section_header": "Page 5",
  "chunk_index": 12,
  "content": "<unmodified extracted protocol passage>",
  "title": "<protocol title>"
}
```

Some experimental chunks also contain `physical_pages`, source spans, heading/body page information and split-boundary flags. The selected v3 corpus retains fixed chunking rather than the experimental section layout.

Parsing is bounded across independent files. Default local chunking uses 160 words and 24-word overlap, preserving page/header context; 160 words is not a 160-token model guarantee. Embeddings are produced in batches, normalized and upserted as unnamed Qdrant vectors using a 384-dimensional cosine schema. UUID5 IDs are deterministic for the source/chunk strategy. Stale chunks are removed only after replacement upserts complete. This avoids deleting the old set before a failed replacement but is not an atomic collection swap.

The manifest supports resumability and content deduplication. A physical page count does not establish that every page was successfully OCRed: native pypdf extraction does not OCR image-only pages. Generated parse output is never a substitute for checking the original PDF when source fidelity matters.

Public download paths are constrained, requests have timeouts/retries and download-size bounds, and manifest replay checks SHA-256. There is no public arbitrary-URL ingestion endpoint in the question API. Downloading trusted-source URLs does not itself prove that all PDF contents or model outputs are safe.

## Retrieval algorithms and caches

### Dense and lexical candidates

The query is inspected for NCT identifiers. Known identifiers become an exact metadata filter. In the selected profile they are removed from semantic query text, so the trial ID scopes the search without dominating embeddings.

For normalized vectors, cosine ranking uses:

```text
similarity(query, passage) = dot(normalize(query), normalize(passage))
```

The local exact-vector cache can score the scoped trial vectors directly. Server mode uses Qdrant queries. BM25 provides a lexical candidate list with term-frequency/length normalization (`k1=1.2`, `b=0.75` in the local implementation). Dense and lexical lists are combined through reciprocal-rank fusion:

```text
RRF(document) = sum(1 / (60 + rank_in_each_list))
```

The selected profile retains up to 60 fused candidates, filters simple repeated-dot-leader layout noise, and uses the cross-encoder to rerank query/passage pairs to the top five. Cross-encoder scores are ranking scores, not calibrated confidence probabilities. No claimed answer-accuracy percentage should be derived from their numeric values.

### Caching and contention

The query-result cache defaults to 256 entries with a 300-second TTL. Cached values are copied so one consumer cannot mutate another result. Configuration and generation participate in the cache key. Same-process ingestion clears caches; external writes can remain stale until expiry.

The local vector/postings cache is separately bounded (up to 16 cached index entries / 60,000 documents across entries) and TTL-based. It caches source/index access rather than a final answer. The shared local model lock serializes embedding/reranker inference to avoid uncontrolled local model contention. Async workflow concurrency therefore does not imply unlimited parallel GPU inference.

## Analysis, source verification and abstention

Analysis uses temperature zero with local Ollama's OpenAI-compatible endpoint. JSON-schema output constrains the answer and integer citation labels. Temperature zero and schema compliance do not establish determinism or factual correctness. The same underlying LLM performs semantic verification; it is not a separate independent clinical expert.

V6 code derives source records rather than trusting model-generated claims. It considers cited passages and bounded sentence/bullet spans, verifies their occurrence on the pinned original page, and selects spans covering recognized answer quantities. Typed records hold a literal numeric statement, quote, source/citation/page, values, operators and units. Automatically extracted clinical field/population are left uninferred; page/source provenance is explicit.

The bounded parser supports common decimal quantities, ranges, comparator phrases and selected units. It recognizes negated bounds such as “no more than” and post-unit phrases such as “years and older.” Unsupported compound units, unknown glyphs, unhandled numeric negations and unsupported notation require review. It does not convert units or establish clinical equivalence.

After source fidelity checks, the verifier receives the actual question, draft and source context. It must return a typed Boolean and reason. Malformed output, unsupported claims and missing/out-of-range/malformed numeric citation groups fail closed. Positive source-ID checks alone do not establish semantic support.

A record's original-source checksum and quote/content fingerprints support auditing. They do not prove that the quote answers the question or that a dataset is clinically representative. The application explicitly abstains when verification fails. A reviewer can acknowledge/reject the evidence; this annotates the run and never turns an unsupported answer into an approved one.

## Persistence, state transitions and failure behavior

The local database has application registry/event tables alongside native LangGraph checkpoint tables. The registry stores run/query/profile/status/lease/result/review metadata, and a separate event sequence supports replay cursors. Native checkpoint serialization restricts supported types with pickle fallback disabled.

Typical states are `queued → running → completed` or `review_required`. Exceptions can produce `failed`; shutdown can produce `interrupted`. Failed/interrupted work can resume with its original capability and a compatible configuration fingerprint. A deletion tombstone prevents execution from racing native checkpoint deletion.

Leases default to 30 seconds and are renewed while a worker owns the run. A per-run OS lock also prevents a still-live but delayed worker from being duplicated after its SQL lease appears expired. This coordinates processes on one host; it is not a distributed consensus/locking service. A dead process's recovery may wait for lease expiry.

Completed nodes are not repeated on checkpoint resume. An in-flight external model request can repeat, so exactly-once execution is not claimed. A profile fingerprint includes implementation/model/retrieval/source settings; changed corpus/model contents behind an unchanged name/path require stronger versioning for production. Preserve old state and matching code rather than forcing incompatible v5 work through v6.

History is bounded by run count, not by an explicit disk-byte quota. Default maximum is 256 runs with up to 2,000 delivery events retained per run. Creating more returns a capacity error until an owned inactive run is deleted. Logical SQLite deletion is not secure erasure. Socket watchers and worker jobs are separate: losing the socket does not immediately cancel the saved workflow.

## API request examples

Create a queued run:

```http
POST /runs
Content-Type: application/json
X-Analyst-Key: <private-server-key-if-required>

{"query":"What age range is specified for patients and healthy controls in NCT01729156?"}
```

The response contains `request_id`, `run_token` and `status`. Save the token privately. Attach over WebSocket:

```json
{"run_id":"<request-id>","run_token":"<run-capability>","after_event_id":0}
```

Read/review/delete with `Authorization: Bearer <run-capability>`. Batch requests use `{"queries":["<question one>","<question two>"]}` and require shared admission when configured. Direct new WebSocket questions can instead supply `query`, `request_id` and `access_key` where required.

Events include queued/running status, agent started/completed information, answer metadata and done/error. They are structured progress/lifecycle messages, not a promise to expose private chain-of-thought reasoning. IDs correlate overlapping questions; saved event IDs deduplicate replay.

HTTP errors distinguish malformed input (422), missing/invalid credentials (401 or intentionally non-enumerating 404 for owned access), forbidden remote creation without configured admission (403), conflicting state/profile (409), and history capacity (429).

## Security model and operational boundaries

Two credentials have separate jobs: the private server key controls admission to shared computation/history, while each random run capability controls ownership of that run. With no server key configured, only direct loopback peers may create work. Reverse proxies have a different connection peer and therefore require a configured key. Spoofable forwarded-address headers are not used to bypass that restriction.

The UI holds the server admission key in memory; browser local storage retains run handles/results/cursors for reconnect. Losing browser storage loses saved capabilities. Same-origin XSS would threaten browser-held capabilities, so React text escaping and restricted source-link schemes are useful controls rather than a full security proof.

SQLite statements use parameters. Source paths stay beneath the configured originals directory; original files must match manifest hashes. WebSocket origins and localhost CORS are checked. CORS is not user authentication. Prompts treat source text as untrusted, and the LLM receives no shell execution or arbitrary write tools. Prompt injection can still manipulate answers, so prompt wording is not treated as a hard trust boundary.

Public multi-user deployment still needs identity/tenant isolation, per-user admission quotas, stronger transport/rate/resource limits, TLS/session policy, operational alerts and backup/retention design. This public-protocol prototype has not established regulatory compliance or suitability for private patient records.

## Fresh-clone setup and reproducibility

A fresh clone contains code, locked dependencies, manifest/evaluation/report artifacts; it does not contain the prepared PDFs, Qdrant indexes, model cache, run state or private `.env`.

For a new checkout, install Python 3.11+ and Node 22.15+, create the environment, install backend development requirements and run `npm ci` in `frontend`. The fully pinned backend lockfile records the tested environment; platform/model-runtime availability still needs checking.

```sh
python3.11 -m venv backend/.venv
backend/.venv/bin/python -m pip install -r backend/requirements-dev.txt
npm --prefix frontend ci
```

Use the manifest replay downloader to recover public PDFs when network access is intended. Keep cloud parsing disabled:

```sh
cd backend
export LLAMA_CLOUD_PAGE_BUDGET=0
.venv/bin/python -m app.data_get.protocols --directory ../data/protocols \
  --from-manifest ../docs/source-corpus.json
```

If rebuilding an index, use a new versioned path and local `--parser pypdf`, plus a new ingestion manifest. Do not overwrite a baseline index/report. A rebuilt index is not automatically the published v3 evaluated artifact: verify provenance, chunk identities, label compatibility and selected settings before applying old scores. The current `run_v6.sh` expects the prepared `data/qdrant-v3` path and cached models.

Install local Ollama/model assets explicitly where needed; this documentation does not activate cloud parsing or model billing. Keep service keys private. Start the three local commands in the setup section in separate terminals. The webpack dev server binds to localhost. The nginx image is pinned by digest; actual nginx → host API routing was tested, while full Compose runtime remains unverified.

## Evaluation protocol and what the numbers mean

Questions/reference evidence were authored against original PDFs and then versioned. Development and heldout trials are disjoint. Relevance judgments are AI-reviewed, not independently clinician-annotated, and were reviewed with ranks/scores hidden. Relevance grades are 0 (irrelevant/conflicting/wrong scope), 1 (partial useful support) and 2 (direct substantially complete support).

For an answerable query:

```text
P@5          = relevant returned slots / 5
Strict P@5   = directly supporting returned slots / 5
Hit@1        = first result is relevant
Hit@5        = at least one relevant result in first five
RR@5         = 1 / first relevant rank, or zero if absent
MRR@5        = average RR@5 across answerable queries
```

Missing slots count as misses. Negative controls are tracked separately rather than inserted into the answerable-query precision average. Exact absent-NCT controls are easy filter tests; they do not measure subtle abstention on unsupported medical facts.

New/changed passages require reviewed labels; evaluators reject unjudged results and stale content fingerprints. The four development questions used to debug v6 are not an independent final evaluation. Broad answer accuracy requires a frozen representative set, original-PDF references and independent grading, including incorrect answers and abstentions.

## Interview explanation

A defensible short explanation is:

> I built a controlled three-stage clinical-document RAG workflow using LangGraph, FastAPI and Qdrant over 150 public protocol PDFs and 10,775 pages. It combines scoped dense/lexical retrieval with reranking, cited local-model answers, verification and abstention, durable checkpoints and WebSocket monitoring. I integrated a capped LlamaParse pilot but repaired the canonical evidence from original PDFs after finding source inconsistencies. Historical local benchmarks measured 40.68% lower retrieval latency and 2.17× faster concurrent multi-question processing. Retrieval quality and clinical accuracy are separate: fresh P@5 was 56.67%, and independent answer accuracy remains unmeasured.

Be ready to explain why fixed graph stages were chosen; how NCT filtering differs from semantic search; how RRF/cross-encoders work; what actually overlaps concurrently; cache/benchmark methodology; same-model verifier limitations; numeric/source checks; prompt injection; run ownership versus shared admission; and why crash recovery is not exactly-once execution.

The [30-question interview guide](docs/interview-readiness-v5.md) provides answer outlines. Its audit findings describe the pre-v6 commit and must be read alongside [the v6 repairs](docs/engineering-results-v6.md). Do not imply that newly added code proves what existed before an earlier resume submission, and explain AI assistance honestly when asked.

## Complete metrics inventory

Compiled from recorded evidence on 6 December 2026. This is an inventory, not a new model or retrieval benchmark. [Machine-readable values and input hashes](docs/metrics-inventory-v6.json).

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

Sources: [fresh retrieval](docs/fresh-retrieval-v3.json), [latency comparison](docs/retrieval-latency-v3.json), [workflow benchmark](docs/workflow-benchmark-v3-structured.json), [v6 model check](docs/runtime-evidence-v6.json), [v6 verification](docs/verification-v6.json), [nginx check](docs/deployment-verification-v6.json), [dependency audit](docs/dependency-audit-v6.json).


## Claims I can defend (v9 evidence boundary)

Independent benchmark reviews are pending; the new benchmark is **not frozen**. Values below are historical measurements, not new v9 experiments. No model or retrieval experiment ran in v9.

| Claim | Measured value | Sample size | Label/evidence type | Caveat |
| --- | --- | --- | --- | --- |
| Corpus scale | 150 distinct PDFs, 10,775 physical pages | 150 public clinical PDFs | Source manifest and PDF/index counts | Physical pages counted, not every page independently clinically validated; “500+ pages” is conservative corpus wording |
| Fresh retrieval precision | P@1 100%; P@3 75%; P@5 56.67%; strict P@5 48.33% | 12 questions across four trials | Historical AI-reviewed relevance labels | Small set; no independent clinical validation; **95% precision is unsupported** |
| Retrieval profile latency change | 470.194 → 278.938 ms; 40.68% reduction | 12 development questions, repeated timings | Instrumented timings | CPU dense-20 versus MPS hybrid-60; combined configuration change, not isolated reranker improvement |
| Concurrent workflow speedup | 2.171×; serial 12.097 s versus concurrent 5.572 s median | Three rounds of four questions per mode | Instrumented local workflow timings | Cache primed; independent questions overlap; dependent agents stay sequential; predates v6 persistence changes |
| Development answer support | 4/4 verifier-supported and original-source checks passed | Four known development questions | Automated verification and source/numeric checks | Not independently measured answer accuracy or 100% reliability |
| Agent architecture | Three LangGraph agent nodes with FastAPI and WebSocket monitoring | Implemented workflow | Code and historical runtime checks | Retrieval → analysis → verification dependencies are sequential per question |
| LlamaParse integration | Four historical cloud documents; 20 reserved pages; current upload budget zero | Ledger entries, four documents | Recorded ingestion/ledger evidence | Say “LlamaParse integration with budget-capped ingestion”; bulk corpus used local parsing. Do not claim all 150 PDFs or 500+ pages were parsed with LlamaParse |
| New benchmark preparation | 50 development proposals plus 100 new test proposals; 20 proposed test hard negatives | 30 disjoint trials overall | AI-assisted authoring; literal PDF anchors | Independent reviews pending; no benchmark freeze or new quality results |

Evidence: [corpus](docs/source-corpus.json), [precision cutoffs](docs/precision-cutoffs-v7.json), [metrics inventory](docs/metrics-inventory-v6.md), [workflow timings](docs/workflow-benchmark-v3-structured.json), [v9 source audit](docs/benchmark-test-source-audit-v9.json), [v9 tool boundaries](docs/benchmark-tools-v9.md).

### Claims to avoid

- “95% retrieval precision” or “95% accuracy”: neither is established by an independently reviewed frozen benchmark.
- “100% answer accuracy,” “clinically validated,” “safe for clinical decisions,” or production reliability inferred from four development answers.
- “LlamaParse processed 150+ documents / 500+ pages”: integration exists, but the bulk corpus used local PDF parsing; the ledger records only four historical cloud documents and 20 reserved pages.
- “40% faster because of reranking” or a fresh BGE/MedCPT improvement: the historical latency comparison changed several retrieval settings; the new harness has not run.
- “2× faster agents within each question”: the measured speedup came from overlapping independent question workflows.
- “150 independently verified benchmark questions,” “frozen benchmark,” or treating proposed hard negatives as confirmed unanswerable questions while reviews are pending.
- General corpus recall, clinically graded hallucination rate, or representative production latency without the corresponding independent measurements.
