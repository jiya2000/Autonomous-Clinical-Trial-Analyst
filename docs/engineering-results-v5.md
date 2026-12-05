# V5: source fidelity and durable local workflows

This upgrade adds two capabilities while retaining RetrievalAgent → AnalysisAgent → VerificationAgent, FastAPI, Qdrant and the existing ingestion integrations. Evidence mode is explicitly enabled by the new local profile. Prior datasets, indexes, reports, source PDFs and the lifetime cloud ledger are preserved. No new cloud parsing or model billing is enabled.

## Evidence verification

The analysis schema now supports up to 12 typed claims with field, population, assessment context, statement, source citation, physical PDF page, an exact quote and declared numeric quantities. In evidence mode:

1. A quote must occur in the cited retrieved passage and on the claimed original PDF page. Matching normalizes Unicode, whitespace and case; it does not paraphrase. The original PDF must match its manifest SHA-256, and paths remain inside `data/protocols`.
2. Values, inequalities and supported units in each statement must match its declared quantities and quoted evidence. Every recognized answer quantity must have a validated claim. Unknown private-font glyphs and unsupported thousands/scientific/negative notation require review.
3. Different numeric definitions in claims with the same declared field, population and context trigger a potential-conflict flag. This is a conservative review signal, not a clinical contradiction determination.
4. Passing literal checks still requires the existing LLM verifier and valid source citations. Failed checks produce an abstention, expose errors and require review. A review acknowledgement/rejection is an audit annotation and never turns an unsupported answer into an approved one.

The numeric grammar is deliberately bounded. It covers simple decimals, common inequalities, hyphen/to/through ranges, age/time/count units and selected laboratory/dose units. It does not perform unit conversion, establish clinical equivalence, prove that all semantic claims are complete, or discover conflicts absent from the retrieved and declared evidence. Semantic assessment still uses the same model and is not independent clinical validation. Native PDF extraction can cause conservative abstentions on difficult layouts.

## Durable runs and reconnect

FastAPI compiles the same graph with `AsyncSqliteSaver` and a restricted `JsonPlusSerializer`; pickle fallback remains disabled. The run registry and native checkpoint tables share a dedicated local SQLite database, separate from the cloud ledger. Checkpoints commit synchronously at node boundaries.

- A completed retrieval or analysis stage survives shutdown and is not rerun on resume. An in-flight stage can run again; this is not an exactly-once guarantee for external calls.
- Socket disconnects detach delivery and leave the background workflow running. Application shutdown interrupts work; after restart, reconnect/resume continues saved stages. Runs do not restart without a client resume/attachment.
- Random run-specific capability tokens protect reads, resume, replay, review and deletion. Only token hashes are stored in the registry. HTTP uses `Authorization: Bearer`; WebSocket attachment sends the token in its message, not its URL. The browser retains handles, results and replay cursors in local storage, reconnects automatically, and ignores repeated event IDs.
- A per-run OS file lock plus SQLite leases prevents competing local workers from executing the same run concurrently, including an expired lease while the original worker is still alive. Dead-process recovery may wait until the lease expires (30 seconds by default).
- A configuration fingerprint rejects resumption with different model/retrieval/evidence settings. Source passages already retrieved are checkpointed; changing a corpus in place before an unfinished retrieval is outside this guarantee.
- History defaults to 256 runs, with up to 2,000 retained delivery events per run. Capacity returns HTTP 429. The UI can delete owned inactive runs, including native checkpoints; completed replay does not invoke agents. Batch responses return the capability token so callers can manage their runs too.

This is a local, single-host design. It does not add accounts, tenant isolation, public-service rate limiting, HA/distributed execution or a clinical approval workflow. Browser history is tied to this origin; clearing it loses its saved capabilities. Checkpoint/history storage needs to be retained across application restarts. Run deletion is logical database deletion, not secure erasure of SQLite free pages.

## Run it

Use three terminals from the repository root, after installing the existing locked dependencies and ensuring the cached local models/corpus are present:

```sh
sh backend/scripts/serve_parallel_ollama.sh
```

```sh
sh backend/scripts/run_v5.sh serve
```

```sh
cd frontend
npm run dev
```

Open `http://localhost:3000`. The profile uses v3 Qdrant, local `llama3:latest` on the isolated 11435 endpoint, MPS by default, structured evidence mode, and zero cloud-page budget. For a CPU host use `INFERENCE_DEVICE=cpu sh backend/scripts/run_v5.sh serve`. It does not edit the real `.env` or stop the original Ollama server on 11434. Keep `data/workflow-runs-v5.sqlite3` and its SQLite sidecars together; `WORKFLOW_MAX_RUNS` and `WORKFLOW_LEASE_SECONDS` are configurable. Execution lock files are stored alongside the database and must not be deleted to bypass active workers.

`sh backend/scripts/run_v3.sh serve` retains evidence mode off unless explicitly overridden. The archived source before v5 is `.handoff/source-before-v5.tar.gz`. Historical performance measurements predate durable persistence and must not be represented as fresh measurements of v5.

## API

| Method and route | Behavior |
| --- | --- |
| `POST /runs` with `{"query":"..."}` | Create a queued run; return its ID and one-time plaintext capability |
| `GET /runs/{id}` | Owned status/result/review snapshot |
| `POST /runs/{id}/resume` | Start or resume the unfinished stages; no rerun for a completed answer |
| `POST /runs/{id}/review` | Record `acknowledge` or `reject`, plus a note; preserves abstention |
| `DELETE /runs/{id}` | Delete owned inactive history and checkpoints |
| `POST /analyze/batch` | Existing concurrent API; results now include owned run handles |
| `/ws/chat/{client_id}` | Attach with `run_id`, `run_token`, `after_event_id`; receive replay and live agent events |

A new WebSocket query remains supported and yields a one-time `run` event with its capability. HTTP creation before attachment is preferable because the client can save its handle before computation starts. There is no unauthenticated history-list endpoint.

## Verification and measured limits

[Verification report](verification-v5.json): **113 backend tests pass**, dependency consistency passes, Python compilation passes, frontend production build/type checking passes and whitespace checks pass. Tests use real LangGraph SQLite checkpointing, original generated PDF fixtures, API lifespans and WebSockets; model responses in deterministic tests are fixtures. They cover stage interruption/restart, completed replay, competing resumes, expired live-worker leases, access failures, ID reuse, capacity, deletion before execution, batch ownership, numeric/quote/page/checksum corruption and non-overriding review.

The acceptance validator checks SHA-256 preservation of **112 prior artifacts**, including all five previous Qdrant indexes, frozen evaluation datasets/reports, ingestion code and the cloud ledger. The ledger remains **20 reserved lifetime pages / four historical documents**. Run from the repository root:

```sh
sh backend/scripts/run_v5.sh verify
```

[Local runtime evidence](runtime-evidence-v5.json) records a real webpack proxy → FastAPI → persisted three-agent workflow using cached embeddings/reranker, MPS, original v3 PDFs and local Llama3. The model's development-question answer **abstained** because the declared numeric claims failed fidelity checks; it was not silently accepted. Completed replay added zero events, invalid-token access was rejected, review did not override the answer, and the owned run was removed afterwards. This is an integration check, not an accuracy benchmark. Browser interaction and visual rendering have not been automated.

The historical v3 retrieval/workflow numbers remain archival: 40.68% lower measured retrieval latency, 2.17× measured concurrent workflow speedup, fresh P@5 56.67%, and no established 95% retrieval precision. No new v5 quality, throughput or latency improvement is claimed. Next work should evaluate evidence-mode answer coverage on a frozen set and seek independent clinical annotations before changing the quality claims.

Implementation references: [LangGraph persistence](https://docs.langchain.com/oss/python/langgraph/persistence), [LangGraph interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts), [SQLite checkpoint adapter 3.1.3](https://pypi.org/project/langgraph-checkpoint-sqlite/3.1.3/). Review here is an application annotation; it is not implemented as a graph interrupt or a medical sign-off.
