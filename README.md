# Autonomous Clinical Trial Analyst

A three-agent clinical-document RAG application built with LangGraph, FastAPI,
Qdrant, SentenceTransformers and optional LlamaParse PDF ingestion. React displays
live workflow and agent lifecycle events over WebSockets.

For the complete technical walkthrough and consolidated metrics, read [PROJECT_DETAILS.md](PROJECT_DETAILS.md) and the [metrics inventory](docs/metrics-inventory-v6.md).

For the complete architecture, upgrade history, setup, evidence and remaining work, see the maintained [implementation record](IMPLEMENTATION.md).

## Current v6 demo and audit repairs

Use `sh backend/scripts/run_v6.sh serve` for the repaired evidence profile with the existing local Ollama/frontend commands. V6 fixes numeric negation and unit parsing, derives verified quotes in code, protects remote creation, repairs nginx/source paths, upgrades frontend dependencies and removes the tracked legacy environment. **146 tests pass**; the final local model check answered **4/4 development questions** with passing source checks, and actual nginx routing passed. These are scoped engineering checks, not 95% retrieval precision. Frontend tooling now requires **Node 22.15+**.

See [setup, fixes and remaining limits](docs/engineering-results-v6.md). Remote/proxied creation requires a private `API_ACCESS_KEY`; enter it in the UI's server-access-key field. Direct localhost demos remain keyless unless configured. Prior v5 results below are historical.

## New opt-in v5 capabilities

Evidence mode checks typed claims against original PDF quotes/pages and numeric values/operators/units, abstaining on mismatches or potential conflicts. Durable LangGraph SQLite checkpoints support stage resumption, token-protected replay, browser reconnect/history and non-overriding review. The same three agents and v3 retrieval corpus remain in use; cloud uploads stay disabled.

Start with `sh backend/scripts/run_v5.sh serve` alongside the existing local Ollama and frontend commands. See [v5 setup, API and limitations](docs/engineering-results-v5.md) and [verification evidence](docs/verification-v5.json). These additions have not been benchmarked for improved accuracy or speed; the measurements below remain historical v3 results.

## Measured implementation state (v3)

| Claim | Observed result |
| --- | --- |
| Three-agent workflow | Retrieval, analysis and verification nodes; concurrent independent questions |
| Document scale | 150 PDFs, 10,775 physical pages, 45,925 source-grounded chunks |
| LlamaParse integration | Four historical cloud parses / 20 pages preserved; v3 evidence locally extracted from original PDFs |
| Retrieval quality | Fresh AI-reviewed set: 56.67% P@5, 48.33% strict P@5, 12/12 relevant first passages; 95% P@5 not established |
| Retrieval latency | 40.68% lower uncached median: 470.2 → 278.9 ms; result cache disabled |
| Concurrent workflows | 2.17× median speedup, three four-question comparisons; all four answers passed the verifier |
| Live monitoring | Native API plus frontend HTTP/WebSocket proxy checks passed |

These are small local benchmarks with explicit scopes, not independent clinical
validation. Read [the complete results](docs/engineering-results-v3.md) and
[defensible resume wording](docs/resume-evidence-v3.md). Historical v1/v2 evidence
is preserved in its original files. New measurements do not establish what existed
when a resume was submitted.

Cloud uploads remain disabled (`LLAMA_CLOUD_PAGE_BUDGET=0`); the unchanged ledger
records 20 reserved lifetime pages. The v3 corpus replaces unverified cloud text
with original-PDF local extraction while preserving raw outputs for audit.

For the tested local profile, use separate terminals from the repository root:

```bash
sh backend/scripts/serve_parallel_ollama.sh
sh backend/scripts/run_v3.sh serve
npm --prefix frontend run dev
```

Open http://localhost:3000. This uses `data/qdrant-v3`, local `llama3:latest`,
Apple MPS, and cached models without editing `.env`. CPU operation is available
with `INFERENCE_DEVICE=cpu`, with different timings. The older baseline setup
and ingestion commands below remain available for reproducibility; they do not
select the repaired v3 profile automatically.

## Architecture

```text
React UI ── WebSocket ── FastAPI ── bounded workflow runner
                                    │
                  RetrievalAgent → AnalysisAgent → VerificationAgent
                       │                 │                │
                 Qdrant + reranker       └── local Ollama ┘
                       ↑
        Concurrent PDF parsing → batched embeddings → indexing
                 LlamaParse or explicit local pypdf
```

There are exactly three agent nodes. A single question has dependent stages;
multiple questions execute concurrently, allowing retrieval, analysis and
verification from different workflows to overlap. This is not a claim that
all three dependent steps run in parallel for one question.

- **RetrievalAgent:** 384-dimensional MiniLM embeddings, Qdrant dense retrieval,
  optional BM25 fusion, and cross-encoder reranking to top-5. The v3 profile uses
  60 candidates, exact NCT filtering, and cached local trial vectors; baseline
  defaults remain 20 dense candidates. A separate TTL result cache serves repeats.
- **AnalysisAgent:** generates an evidence-grounded draft with numbered citations.
- **VerificationAgent:** receives the actual source context, checks support, and
  abstains on malformed/negative verdicts or invalid citation references. This
  model-based check is not a guarantee of clinical correctness.
- **Monitoring:** queued/running workflow status and agent started/completed
  events arrive during execution, with request IDs and elapsed times.
- **Concurrency:** one application-wide semaphore bounds active workflows;
  ingestion overlaps parsing of independent PDFs while serializing local model
  inference and vector writes.

## Local setup (Python 3.11+, Node 22.15+)

```bash
python3.11 -m venv backend/.venv
backend/.venv/bin/python -m pip install -r backend/requirements-dev.txt
cd frontend
npm ci
cd ..
```

Use `backend/requirements.lock.txt` to reproduce the full verified Python
package versions. Model weights are downloaded on first use. For local tests or
embedded Qdrant, no Docker is required.

Start Ollama separately and install a model:

```bash
ollama pull tinyllama
ollama serve
```

In one terminal:

```bash
cd backend
export QDRANT_PATH=../data/qdrant
export HF_HOME=../.cache/huggingface
# Set LLM_MODEL=llama3:latest if using that installed model instead.
.venv/bin/python -m uvicorn app.main:app --port 8000
```

In another:

```bash
cd frontend
npm run dev
```

Open http://localhost:3000. The development server proxies WebSocket and API
requests to port 8000. Sending additional questions overlaps independent
workflows; request IDs correlate their events and answers. `GET /health` is a
liveness check, not a dependency readiness guarantee.

**Embedded Qdrant allows one process to open its path at a time.** Stop the
backend before ingestion or benchmarking against the same path. Use Qdrant
server mode for simultaneous ingestion, serving and benchmarks.

## Ingest real documents

### Public protocol corpus

```bash
cd backend
.venv/bin/python -m app.data_get.protocols --directory ../data/protocols \
  --from-manifest ../docs/source-corpus.json
export QDRANT_PATH=../data/qdrant
export HF_HOME=../.cache/huggingface
# First check your remaining free credits in LlamaCloud.
export LLAMA_CLOUD_API_KEY='configure-locally'
export LLAMA_CLOUD_PAGE_BUDGET=20
.venv/bin/python -m app.ingestion.corpus ../data/protocols \
  --parser hybrid --manifest ../docs/pdf-ingestion-report.json
```

LlamaParse sends documents to LlamaCloud and uses the configured account's
service/credits. No key is included. `.env` values can be configured from
`backend/.env.example`; never commit real credentials. The checked-in source manifest pins URLs and SHA-256 hashes for reproducibility.
Public downloads are
bounded to three concurrent requests with retry/backoff and a 30 MB per-file
limit. The source URL construction follows ClinicalTrials.gov's observed public
CDN pattern; downloads validate PDF headers and physical page counts.

For local text extraction without a LlamaCloud key, **explicitly** select:

```bash
.venv/bin/python -m app.ingestion.corpus ../data/protocols \
  --parser pypdf --manifest ../docs/pdf-ingestion-report.json
```

This does not exercise LlamaParse. pypdf does not OCR image-only pages. Each
report records its actual parser. Only distinct content hashes with successful
indexing count toward document/page totals; downloads alone do not count.
Physical page totals describe source PDFs, not a claim that OCR succeeded on
every page. Re-ingestion uses stable UUIDs and removes stale chunks. Both parser
paths use the same `content` payload and unnamed vector schema as retrieval.

### Limited cloud parsing with local fallback

The default ingestion mode is `hybrid`. Cloud uploads are **disabled by default**
(`LLAMA_CLOUD_PAGE_BUDGET=0`). Once you have checked your remaining free credits,
you may explicitly set a project budget of **up to 20 pages**. No individual cloud
submission may exceed **10 pages**. Larger documents use local parsing.

- The shared SQLite ledger at `data/llamaparse-usage.sqlite3` reserves pages
  atomically before submission, including across concurrent runs.
- This is a **lifetime project cap**, not a monthly counter. It never resets
  automatically. Keep the ledger and share its path across project copies/jobs;
  deleting or replacing it loses that protection.
- Successfully parsed cloud text is cached in the ledger. Failed or uncertain
  requests retain their reservation and are not automatically resubmitted.
- An HTTP request guard blocks duplicate upload POSTs from SDK retries. Result
  polling remains allowed. Each request explicitly caps the number of pages.
- Hybrid ingestion falls back to local parsing on cloud errors, missing keys,
  exhausted budgets or oversized PDFs. Previously indexed local documents are
  reused rather than parsed/embedded again when an upgrade cannot proceed.
- Reports record the **actual parser for each document**, not just the requested
  hybrid mode. A partial LlamaParse run does not mean the whole corpus used it.

The pinned cloud mode is `parse_page_with_llm`, with premium/automatic modes off.
Check current provider pricing and remaining account credits before enabling it:
https://developers.llamaindex.ai/llamaparse/general/pricing/
The ledger tracks this project only; it cannot see other account activity,
provider-side billing, retained storage, or future pricing changes. Keep the
account on its free allowance with paid auto-reload disabled if you want no
service charges. No cloud requests were made to validate these safeguards.

The existing full local ingestion took **612.85 seconds (~10 minutes)**, including
embedding and indexing 150 PDFs / 10,775 pages. That is a one-time measured run,
not a parser-only timing or a prediction for every computer. Queries search the
saved vectors and do not repeat PDF parsing. For new large text-PDF batches,
PyMuPDF is an alternative worth benchmarking; scanned pages require OCR or a
cloud parser, and complex tables may need layout-aware extraction.

### Included study records

```bash
.venv/bin/python -m app.ingestion.ingest_diabetes_trials \
  --input ../diabetes_trials.json --report ../docs/study-ingestion-report.json
```

The bundled dataset has 200 structured study records. Study records are reported
separately from PDFs and are never converted into invented page counts.

## Evaluate the resume claims

The implementation does **not** set precision, latency reduction, or speedup to
95%, 40%, or 2×. Those are measurement targets. See
[docs/claim-status.json](docs/claim-status.json) when generated for the latest
verified state. A benchmark produced now does not establish historical results.

```bash
cd backend
export QDRANT_PATH=../data/qdrant
export HF_HOME=../.cache/huggingface
.venv/bin/python -m evaluation.benchmark lookup-set --output evaluation/lookup-set.json
.venv/bin/python -m evaluation.benchmark retrieval --dataset evaluation/lookup-set.json \
  --rounds 3 --output ../docs/retrieval-benchmark.json
.venv/bin/python -m evaluation.benchmark workflows --rounds 3 \
  --output ../docs/workflow-benchmark.json
.venv/bin/python -m evaluation.claims --reports ../docs --output ../docs/claim-status.json
```

The lookup set uses source titles and generated labels for a source-identification
smoke test. The checked-in [clinical dataset](backend/evaluation/datasets/clinical-trial-passages-v1.json)
adds factual questions, original-PDF evidence, source-separated splits and
explicit passage judgments. Its labels are AI-reviewed, not independent human
or clinician annotations. Validate it and run the factual benchmark separately:

```bash
.venv/bin/python -m evaluation.validate_clinical_dataset
.venv/bin/python -m evaluation.benchmark retrieval \
  --dataset evaluation/datasets/clinical-trial-passages-v1.json --rounds 3 \
  --output ../docs/clinical-retrieval-benchmark.json
```

The [dataset methods](backend/evaluation/datasets/README.md) define the label
rubric, pooling limits, metric denominators and steps for preparing a new
version. Source identity alone is not accepted as a clinical relevance label.

Latency reports separate uncached retrieval, cold-cache retrieval, and repeated
warm-cache retrieval. Cache gains cannot be generalized to unseen queries.
Workflow comparisons run the **same graph and models** sequentially and
concurrently, alternate run order, warm up the LLM, and report actual samples,
verification outcomes and machine/package details. A local LLM can serialize
inference and prevent a 2× improvement; use measured results.

The claims audit checks that corpus point IDs actually exist in Qdrant. It exits
nonzero while required numerical claims or LlamaParse corpus processing remain
unverified. Keep this evidence visible during interview preparation.

## Clinical evaluation dataset

The [clinical passage dataset](backend/evaluation/datasets/clinical-trial-passages-v1.json)
contains 24 answerable questions across eight trials plus four missing-trial
controls. It includes reference answers, original PDF page citations, content
fingerprints and 141 explicit passage judgments. Four development trials and four
heldout trials are separate. Labels were reviewed by AI, not independently by a
human or clinician. Queries name a trial ID, so results measure within-trial
passage ranking rather than corpus-wide discovery.

The baseline measured **40% precision@5**, **83.33% hit@1**, **91.67% hit@5**
and **0.875 MRR@5** on answerable questions. Hit metrics include correct partial
support and do not establish complete answer correctness. These scores differ
from title lookup, which measures another task. Full methods and reproduction
commands are in the [dataset README](backend/evaluation/datasets/README.md).

The evaluator rejects unjudged results, stale passage fingerprints, missing PDF
quotes and trial overlap between development/heldout splits. Missing-trial
controls are reported separately and do not inflate answerable precision.
See `docs/clinical-dataset-validation.json` and `docs/clinical-retrieval-benchmark.json`.

Evaluation also caught conflicting age criteria in a cloud-parsed document.
The original PDF was used to establish the reference answer; unsupported parsed
passages are hard negatives. This remains an open source-quality issue in
`docs/clinical-data-quality-findings.json`; the baseline corpus was preserved.

## Parallel model-serving profile

Application concurrency cannot accelerate an inference server that processes
requests one at a time. An isolated local server can be started without changing
the existing server on port 11434:

```bash
sh backend/scripts/serve_parallel_ollama.sh
```

In the backend/benchmark terminal, set:

```bash
export VLLM_URL=http://localhost:11435/v1
export LLM_MODEL=llama3:latest
```

This profile requests four Ollama inference slots with 4096 context tokens per
slot. It requires sufficient model memory. Re-run the workflow benchmark on the
chosen profile; parallel capacity alone does not establish a speedup. The first diagnostic run against the existing host server measured **0.83×**
batch speedup, but also exposed malformed verifier replies. It is explicitly
marked invalid for resume claims. Its diagnostic samples remain in
`docs/workflow-benchmark-default-server.json`. The verifier now requests structured
JSON, and new timing runs reject malformed verifier replies or batches with no
verified answers.

## Tests

```bash
cd backend
.venv/bin/python -m pytest -q
cd ../frontend
npm run build
```

Tests cover actual embedded-Qdrant indexing/search compatibility, stable IDs,
stale-chunk removal, deduplication, parser failures, cache isolation and
invalidation, source-grounded fail-closed verification, concurrency bounds and
live WebSocket events delivered before model completion. Test model calls are
stubbed; benchmark runs use real models and are reported separately.

## Docker

```bash
docker compose up --build
# In another terminal, ingest bundled records:
docker compose exec backend python -m app.ingestion.ingest_diabetes_trials \
  --input /app/diabetes_trials.json --report /reports/study-ingestion-report.json
```

Ollama runs on the host at `host.docker.internal:11434`. The three Compose
services are frontend, backend and Qdrant. Models and database contents persist
in separate volumes. `clinical_protocols_v2` avoids silently mixing the old
incompatible vector schemas. Existing collections are not deleted.

For PDF ingestion inside Docker, place PDFs under `data/protocols` and use
`docker compose exec backend python -m app.ingestion.corpus /data/protocols
--parser hybrid --manifest /reports/pdf-ingestion-report.json` after exporting
the LlamaCloud key in the shell used to start Compose.

This is a research prototype for protocol exploration, not a validated clinical
decision system. The verifier uses the same underlying LLM as analysis. There is
no production authentication or clinical safety validation.
