# Implementation record

Last updated: 6 December 2026. This is the maintained overview of the complete project through v6. Update this file whenever behavior, setup, verification, measured claims or remaining work changes. Keep historical reports immutable and link new evidence. Use [PROJECT_HANDOFF.md](PROJECT_HANDOFF.md) for chronological investigation notes and continuation details; its older sections describe historical states.

The standalone [full project details](PROJECT_DETAILS.md) expand this record with algorithms, data contracts, lifecycle, failure behavior and the [consolidated metrics inventory](docs/metrics-inventory-v6.md). Regenerate metric values with `cd backend && .venv/bin/python -m evaluation.metrics_v6` when source reports change.

## Benchmark-first hold (v8)

Tuning is paused pending source/reference verification and two real independent human reviews. A [50-question development review packet](docs/benchmark-review-instructions-v8.md) has pinned-PDF/page/quote checks: 40 answerable reference candidates and ten negative proposals still needing full-protocol confirmation. The other 100 test questions remain unfinished. No benchmark is frozen; the actual freeze command rejected blank forms. The full suite passes163 tests. This is benchmark preparation, not new accuracy/precision evidence or a production profile change.

## V7 evaluation follow-up

The production application remains v6. New [controlled precision tooling](docs/retrieval-roadmap-v7.md) adds historical frozen-ranking P@1/P@3/P@5: 100% / 75% / 56.67% on the same 12 AI-reviewed fresh questions. The development-only 60-vs-100 candidate experiment left ordered top-five lists unchanged, so 60 remains selected. A 150-question draft pack (50 development, 100 test; 30 disjoint trials) and independent blind-review/agreement/adjudication tools are prepared. The pack is not frozen or scored; independent source review is pending. No production model or corpus was changed, and the 95% precision claim remains unsupported.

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
