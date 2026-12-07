# Interview readiness and implementation audit

Audited 6 December 2026 against commit `7f15644388afdfc7e7e75ca158c1437601615a2a`. This is a review of the current implementation, not a record of fixes. Machine-readable results: [interview-audit-v5.json](interview-audit-v5.json). Architecture/history: [IMPLEMENTATION.md](../IMPLEMENTATION.md).

## Decision

**Presentable as a substantive local engineering prototype, with an honest description and a rehearsed v3 demo. It is not fully production-ready, and the original description cannot be repeated unchanged.** The core stack, real corpus, concurrent workflow and monitoring exist. The 95% retrieval-precision claim is unsupported. V5 adds useful reliability mechanisms, but its current numeric checker has correctness bugs and the current local model abstained on all four audited development questions. Do not present v5 as a proven quality improvement or choose it for a successful-answer demo until corrected and re-evaluated.

An interview does not require a flawless production system. It does require explaining what actually runs, how it was measured, where it fails and how you would improve it. Only describe implementation work and decisions you understand; be transparent about AI assistance when asked. Current evidence cannot establish what existed at the time an earlier resume was submitted.

## What was freshly checked

| Check | Result |
| --- | --- |
| Backend tests | 113 passed in 2.67 seconds |
| Frontend production build/type checking | Passed |
| Dependency consistency / Python compilation | Passed |
| Compose syntax | Passed; actual Docker runtime unavailable because daemon was not running |
| Original corpus | All 150 SHA-256 values and page counts matched; total 10,775 physical pages |
| Prior artifacts / ledger | 112 prior artifacts unchanged; 20 lifetime pages / four historical cloud documents; upload budget zero |
| Real v3 API/proxy/model workflows | 4/4 answers accepted by the LLM verifier on the existing four development questions |
| Real v5 API/proxy/model workflows | 0/4 answers accepted; all withheld after structured claim fidelity failures |
| Real disconnect/reconnect | Interrupted socket delivery during analysis and successfully replayed the completed answer in each profile |
| Unauthorized run access | Incorrect token rejected; owned test runs deleted after use |
| npm advisory scan | Four affected package entries: one critical, one high, two moderate; in development-server dependency tree |
| npm production-only scan | Zero advisory findings |
| OSV Python scan | No advisory matches for 135 pinned package versions; not a proof of security |
| Tracked text credential-pattern scan | 4,169 files scanned; no boundary-aware credential-pattern matches; not a complete history audit |
| CodeRabbit | CLI unavailable; no external CodeRabbit review ran |

The real model questions concerned age, TWB-103 applications, adrenal-neoplasm size and ABI interval. V3 answers were 50–70, weekly/up to 12 applications, less than 5 cm, and 0.4–0.9. “Accepted by verifier” is not independent clinical validation. These are four known development questions, not an accuracy estimate or fresh heldout test. No new speed benchmark was run. Browser interaction/visual rendering, container runtime, load testing and comprehensive penetration testing were not performed.

## Findings to address

### 1. High: numeric inequality checks can accept the opposite bound

Location: [evidence.py](../backend/app/evidence.py), `quantities()` operator detection.

Reproduced:

```text
Source quote: Eligible participants are no more than 18 years old.
Expected: <= 18 year
Actual parse: > 18 year
Claim: Participants are more than 18 years old.
Declared quantity: > 18 year
Literal evidence check: valid=True
```

`no less than` and `not greater than` have similar negation failures. This proves a deterministic-check bypass, not a successful exploit of the complete LLM-verification pipeline. The downstream semantic verifier might reject the claim, but that cannot justify advertising the numeric layer as reliable.

Fix direction: recognize negated comparator phrases before suffix matches, anchor recognized expressions, reject ambiguous/unsupported operators and add adversarial regression cases. Separately, `5 mg/kg/week` is incorrectly shortened to `mg/kg`, and `18 years and older` is treated as equality. Unknown unit suffixes must fail closed rather than partially match. Ranges should be evaluated for association of numbers and units, not merely membership in an unscoped bag of values.

### 2. High: v5 answer coverage is currently poor

All four audited v5 questions abstained because of missing/mismatched numeric declarations or invalid structured claims; v3 answered all four. Abstention avoids returning unverified assertions but does not establish a useful answering system. Unit tests with compliant fixture outputs did not reveal the local model's actual coverage.

Fix direction: inspect model drafts/claim schemas, improve common numeric-expression handling, provide clear schema guidance, and evaluate supported-answer coverage plus incorrect-acceptance rates on a frozen set. Do not weaken checks simply to make the examples pass. Do not tune on heldout/fresh test labels.

### 3. High for the container demo: nginx omits the new run API

Location: [frontend/nginx.conf](../frontend/nginx.conf). It proxies `/ws`, `/analyze` and `/health`, but not `/runs`. The current UI creates runs using `POST /runs`; the nginx-served version would hit static handling instead of FastAPI. Webpack development proxy routing does include `/runs`, which explains why local proxy tests pass.

Fix direction: route both the exact `/runs` path and `/runs/` descendants to the backend, preserving authorization/methods. Exercise creation, status, resume, review and deletion through the actual nginx container. This finding is from static routing inspection; the daemon was unavailable for runtime reproduction.

### 4. Medium: the container manifest mount does not match evidence lookup

`OriginalPDFs` resolves its manifest under `/docs/source-corpus.json` for the container's `/app/app/evidence.py` layout. Compose mounts repository docs at `/reports`, and the Dockerfile does not copy the manifest into `/docs`. Enabling evidence mode in this deployment would therefore fail its original-source check. `/data/protocols` itself matches the data mount.

Fix direction: use explicit configurable original-source/manifest paths or a matching read-only manifest mount. Add a container-level evidence integration check. Evidence mode is not enabled by the current Compose configuration, so this is an enablement gap rather than proof of a running container failure.

### 5. Critical advisory in development dependencies

Installed chain: `webpack-dev-server@5.2.7 → sockjs@0.3.24 → websocket-driver@0.7.5` and `uuid@8.3.2`. npm reports four affected package entries, including a critical `websocket-driver` advisory for message corruption/DoS. See the [GitHub advisory](https://github.com/advisories/GHSA-v36f-rjg3-3v46). The production-only npm scan returned zero findings; these packages are development-server tooling, not evidence that the compiled React bundle has the same server-side exposure.

Fix direction: upgrade compatible tooling/transitive dependencies, inspect the proposed major-version migration and retest webpack/proxy/WebSocket behavior. Do not blindly run a force update. Keep the development server bound to localhost, not a public endpoint. Scanner severity is retained; exploitability of this exact server configuration was not demonstrated.

### 6. High if publicly exposed: anonymous global capacity exhaustion

`POST /runs` requires no user identity, and the history limit is global. In an isolated temporary database with capacity three, anonymous requests returned `201, 201, 201`, followed by `429` for the next caller, without running any model. The concurrency semaphore limits active inference; it does not provide authenticated admission control or fair per-user quotas. CORS is not authentication.

For the current localhost prototype this is an acknowledged boundary. Before a public deployment, add authenticated creation, per-user quotas/rate limits, bounded queues, transport/body limits, retention/recovery policy and monitoring. Avoid pretending a run capability token is a complete user/account system. This maps to [OWASP API resource-consumption guidance](https://api-security.owasp.org/editions/2023/en/0xa4-unrestricted-resource-consumption/).

### 7. Medium: virtual environment remains tracked

`git ls-files backend/venv` reports 4,131 tracked files, including a Windows environment. `.gitignore` does not remove already-tracked files. This pollutes review/search, includes stale vendored dependencies and makes the repository look unreproducible.

Fix direction: untrack the environment in a dedicated cleanup commit while retaining local files, and install from committed dependency specifications. Do not delete data, private environments or the cloud ledger. The tracked environment was not treated as the application runtime in the dependency audit.

### Additional design boundaries to explain

- Analysis and verification use the same LLM and can share correlated errors. Correct citations and exact quotes do not prove a claim's clinical meaning, population or assessment context.
- Prompts label documents as untrusted, but this is not a hard prompt-injection boundary. The graph does not grant the LLM shell/database-write tools, which limits action impact. Model-output manipulation and corpus poisoning remain relevant. See [OWASP prompt-injection guidance](https://genai.owasp.org/llm2026/llm012026-prompt-injection/).
- Browser capabilities are saved in local storage. React escapes rendered text and source links are allowlisted, but an eventual same-origin XSS could steal stored handles. There are no full login/tenant controls or credential rotation/revocation mechanisms beyond deleting a run.
- SQLite/file locking is single-host. Completed nodes are durable; an in-flight model call may repeat after a crash. It is not exactly-once processing.
- `/health` is a liveness response, not a readiness probe for embeddings, Qdrant and the model server.
- Embedded Qdrant is convenient locally but warns about collections above 20,000 points; this corpus has 45,925. Server-backed indexing and bounded retrieval resources need separate scale testing.
- The data is public trial documentation. The project has not established suitability for private patient data, regulatory use or clinical decision-making.

## Match to the interview description

| Original phrase | Defensible status |
| --- | --- |
| Three-agent system using LangGraph/FastAPI | Implemented: retrieval, analysis and verification nodes; controlled workflow, not open-ended autonomous planning |
| 150+ clinical documents / 500+ pages | 150 distinct PDFs and 10,775 physical pages verified; use the exact numbers |
| Concurrent workflows | Implemented across independent questions; dependent agents within one question remain sequential |
| Qdrant semantic retrieval | Implemented, with v3 BM25/dense fusion and cross-encoder reranking |
| LlamaParse ingestion | Integrated; four historical PDFs / 20 pages parsed in the capped pilot. Current v3 corpus uses original-PDF local extraction after source repair; do not imply all 150 documents use LlamaParse |
| 95% retrieval precision | Unsupported. Fresh AI-reviewed P@5 is 56.67%, strict P@5 is 48.33%. Remove 95% rather than redefine precision |
| 40% lower retrieval latency | Historical v3 combined CPU dense20 → MPS hybrid60 local comparison measured 40.68%; not an isolated algorithm-only gain or a fresh v5 benchmark |
| 2× faster processing | Historical v3 four-question sequential/concurrent test measured 2.17× median over three rounds; not simultaneous dependent agents or a production-scale guarantee |
| WebSocket monitoring | Implemented and fresh transport/reconnect checks passed; full browser visual interaction remains untested |

Suggested wording:

> Built a three-stage clinical-document RAG workflow with LangGraph, FastAPI and Qdrant over 150 public protocol PDFs / 10,775 pages, with optional LlamaParse ingestion and live WebSocket monitoring. A scoped local benchmark measured 40.68% lower retrieval latency and 2.17× faster concurrent multi-question processing. Added source citations, abstention safeguards and resumable local workflows; evaluated retrieval on versioned PDF-backed, AI-reviewed datasets.

Do not attach 95% precision to that wording. If asked about retrieval quality, report the actual metric and limitations. If the old resume has already been submitted, explain the correction directly rather than defending an unsupported number.

## Questions you should be ready to answer

### Architecture and implementation

1. **Why LangGraph rather than a few chained functions?** It makes the three stages, shared state, event emission and durable node-boundary recovery explicit. Plain functions would also work for this small fixed pipeline; the value here is controlled orchestration and persistence.
2. **Are these truly autonomous agents?** They are role-specific graph nodes with fixed dependencies. There is no open-ended planner, dynamic tool selection or independent agent negotiation. Explain that distinction instead of overstating autonomy.
3. **What exactly runs concurrently?** Independent questions share a bounded semaphore; their retrieval/analysis/verification overlap. One question still follows retrieval → analysis → verification. Blocking retrieval/model work is moved off the event loop or uses asynchronous calls.
4. **Why Qdrant, and what is stored?** Normalized 384-dimensional embeddings, stable point IDs and text/provenance payloads. Cosine similarity narrows candidates; a cross-encoder performs more expensive query-passage scoring before selecting five.
5. **Why hybrid retrieval?** Dense retrieval helps semantic matches; BM25 preserves exact protocol terminology and numeric/lexical clues. Reciprocal-rank fusion combines ranks rather than directly mixing incomparable raw scores.
6. **Why strip NCT IDs from semantic text but retain a filter?** The identifier selects the correct trial via metadata; removing it from embedding/reranker text reduces irrelevant identifier influence. Unknown-trial discovery is a separate evaluation task.
7. **How did you choose chunk size?** The selected profile uses fixed 160-word chunks with 24-word overlap and original-page provenance. Section-aware v4/v4b experiments regressed on development quality and were not promoted. Word counts are not token counts; tables/OCR remain limitations.
8. **What happens during ingestion or reingestion?** Parse, chunk, embed in batches, upsert stable/versioned IDs, then remove stale points and invalidate caches. This is not a transactional zero-downtime corpus swap; a versioned collection promotion would be stronger for production.
9. **Why both LlamaParse and local extraction?** Cloud parsing is an optional bounded pilot. Source audits found generated text inconsistent with an original PDF, so the canonical corpus uses locally extracted original text. Larger LLMs cannot repair a corrupted evidence source by themselves.
10. **How is caching kept correct?** TTL, capacity limits, defensive copies, same-process invalidation and source/config keys. External writes may remain stale until expiry. Cache timing must be distinguished from uncached retrieval.

### Measurement and quality

11. **How did you calculate precision?** For P@5, count relevant returned slots and divide by five, including missing slots as misses. Grades 1/2 are relevant; strict precision uses grade 2. Average over the defined answerable questions. It is not answer correctness or source-title accuracy.
12. **Where did 95% come from?** Current evidence does not establish it. State the actual fresh P@5 and explain why the claim was corrected. Do not substitute 12/12 relevant first passages for 95% P@5.
13. **Who annotated the data?** AI-reviewed judgments with original-PDF reference checks, shuffled review and versioned hashes. There is no independent clinician ground truth. Known NCT-scoped questions and a small pooled set limit generalization.
14. **How did you avoid test leakage?** Tune on development trials, freeze settings, evaluate disjoint heldout trials without tuning, and retain fresh trial evaluations. Visible labels are an auditability tradeoff; future independent sealed evaluation would be stronger.
15. **How was the 40% improvement measured?** Median uncached retrieval latency with warmed models on the same development questions and corpus. CPU dense20 was compared with MPS hybrid60 plus other selected optimizations. It measures the combined profile, not an isolated reranker/hybrid contribution.
16. **How was 2× measured?** Same graph/model/questions/settings, sequential versus concurrent batches of four, three rounds, median ratio about 2.17. Amdahl's law, model slots, memory pressure and inference serialization limit scaling; more tasks do not imply linear speedup.
17. **What if the verifier is wrong?** It can be wrong, especially with the same underlying model. Source fidelity and citation checks reduce specific failures but do not guarantee clinical truth. Independent evaluation, stronger adversarial cases and human review are needed.
18. **Does abstention mean the system is accurate?** No. Measure incorrect acceptance and useful-answer coverage together. The fresh v5 result of 0/4 demonstrates that conservative checks can make the system unhelpful even while withholding risky assertions.

### Vulnerabilities, reliability and production tradeoffs

19. **Can a PDF prompt-inject the model?** Yes, retrieved content is an input surface. Instructions mark it as untrusted; no privileged LLM tools are exposed. That limits action impact but does not prevent answer manipulation. Provenance, constrained outputs, adversarial evaluation and application-enforced permissions are still required.
20. **How do you prevent numeric hallucinations?** Quote/page/hash and bounded value/operator/unit checks, followed by semantic verification and abstention. Disclose the reproduced negation/unit-parser bugs; they need fixes and regression tests before claiming this layer is reliable.
21. **Can someone access another run?** Reads/resume/review/delete require a random run capability checked against a stored hash. No list endpoint is exposed. A stolen capability still grants access, and this is not full account/tenant authorization.
22. **What is the DoS risk?** Anonymous creation can exhaust global history, and inference consumes finite memory/CPU/GPU. A semaphore only bounds active work. Public deployment needs authenticated admission, fair quotas, request/connection limits and queue/backpressure policies.
23. **What about XSS and SQL injection?** React renders text rather than injecting HTML, links use a restricted scheme/domain check, and SQLite values use parameterized statements. These are useful controls, not proof against every injection path. Browser-stored capabilities increase the consequence of any future XSS.
24. **How do crash recovery and duplicate prevention work?** Native synchronous checkpoints retain completed nodes. Token ownership, SQL leases and per-run OS locks coordinate local execution. A killed in-flight stage can repeat, and a stale dead-worker lease may delay recovery. Do not claim exactly-once model calls or distributed locking.
25. **Why SQLite rather than Redis/Postgres/Celery?** It is cheap and appropriate for a single-host prototype. Multi-host production would need a supported shared checkpointer/store and durable worker/queue design, with separate idempotency and tenant authorization.
26. **How do you prevent cloud overspending?** Budget defaults zero, a persistent lifetime ledger reserves pages before upload, failed/uncertain requests remain charged, successful output is cached and duplicate POST retry is blocked. The local ledger is not a verified account billing balance.
27. **Could this process private patient records?** That has not been established. Current data is public trial documentation. Private data requires an explicit data-handling/security design and review; do not claim regulatory compliance or clinical suitability.
28. **How do you secure dependencies?** Lock versions, scan advisory databases, inspect transitive paths, distinguish dev from deployed dependencies and retest upgrades. The audit found development-tool advisories; the production-only frontend and pinned Python scans returned no matches, which is not a security guarantee.
29. **What would break in deployment today?** Missing nginx `/runs` routing and the original-manifest mount mismatch; Docker runtime is unverified. Clean-clone setup also needs corpus/model preparation. The checked-in virtual environment should be untracked.
30. **What would you improve next, and why?** First correct the numeric parser and demonstrate useful v5 coverage; patch development dependencies and deployment routing; clean repository artifacts. Then add frozen regression gates, observability, browser/container tests and production admission/authentication controls as scope requires.

## Demo plan

1. Address dependency exposure and the audit's relevant bugs before presenting the affected features. Keep services local; do not use this as a public clinical service.
2. For the answering demo, use `run_v3.sh serve` with cached local models, prepared v3 corpus and the separate Ollama server. Demonstrate one supported source-linked answer, then the live agent trace and a reconnect.
3. Explain source provenance, exact NCT scope and the distinction between retrieval relevance and clinical correctness. Show the evaluation reports rather than only reciting numbers.
4. Present v5 checkpoints as a tested reliability mechanism and its evidence layer as an unfinished improvement with demonstrated limitations. Do not hide the current 0/4 answer coverage.
5. Be prepared to open the code and explain the semaphore, graph state, reranking, failure path, token check and checkpoint resume. A polished demo is not a substitute for understanding these implementation choices.

No source code, original benchmark reports, datasets, indexes, private `.env` or cloud ledger was modified during this audit. Temporary local model/API/frontend jobs were stopped. Findings and interview preparation were saved locally; this review did not commit or push changes.
