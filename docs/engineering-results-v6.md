# V6 audit fixes and current demo profile

Updated 6 December 2026. This release addresses the concrete findings from the [v5 interview audit](interview-readiness-v5.md). Original data, frozen datasets, prior reports, the three-agent graph and zero cloud-upload budget are preserved. The current local demo entry point is `sh backend/scripts/run_v6.sh serve`.

## Changes and evidence

| Audited issue | Repair | Verification |
| --- | --- | --- |
| Negated inequality parsed backwards | Long comparator phrases precede suffix matches; negated age bounds and post-unit bounds are recognized. Unhandled negation and unsupported mathematical operators require review | Opposite-bound bypass and comparator regressions |
| Unknown compound unit partially accepted | Match complete unit tokens and reject unsupported slash suffixes rather than reducing `mg/kg/week` to `mg/kg` | Unsupported-unit regressions |
| Model-generated numeric claims caused abstentions | Model returns answer/citation JSON; code selects source spans and extracts quantities. Quotes must exist in both cited retrieved text and pinned original PDF pages. Numeric answer coverage and the semantic verifier remain mandatory | Source corruption/invented-quantity/opposite-bound tests; final real-model check 4/4 |
| False conflict between complementary facts | Compare matching declared scopes, units and bound operators, rather than treating a dose, duration and application count as competing definitions | Same-bound conflicts still flagged; complementary bounds/units accepted |
| Product IDs interpreted as measurements | Generic hyphenated alphanumeric identifiers are excluded; clinical grade/day labels retain numeric meaning | Product-ID and grade regressions |
| Long joined PDF chunks prevented quote selection | Extract verified bullet/sentence spans as well as complete short passages | Long-bullet-span regression |
| Missing production `/runs` routes | nginx proxies exact `/runs` and `/runs/` descendants to FastAPI | Actual nginx container → API checks for create/read/resume/review/delete and WebSocket replay |
| Container manifest path mismatch | Configurable `ORIGINAL_PDF_ROOT` and `SOURCE_MANIFEST_PATH`; Compose explicitly uses `/data/protocols` and `/reports/source-corpus.json`, with docs mounted read-only | Configured source-path tests and Compose syntax |
| Anonymous remote creation could exhaust global capacity | Without a configured key, only direct loopback peers may create work. With a key, HTTP creation/batch and new WebSocket queries require it. Existing run operations still require the separate run capability | Remote admission tests and actual nginx key rejection/acceptance |
| Vulnerable frontend development dependency tree | webpack-dev-server 6.1, CLI 6, updated lockfile, Node >=22.15, localhost dev-server bind; migrated proxy `context` to `pathFilter` | npm audit zero findings; build and real proxy/WebSocket checks |
| Obsolete nginx base | Production frontend uses the locally tested stable-alpine nginx image pinned by digest | Actual nginx test with that digest |
| 4,131 virtual-environment files tracked | Removed from Git index with `--cached`; local files preserved. Ignore generated document/scratch directories | Zero tracked legacy environment files; local `pyvenv.cfg` still present |

## Deterministic evidence extraction

The application no longer relies on the model to invent structured quotes, physical pages, numeric declarations or clinical scope labels. The analysis still uses the existing answer/citation JSON format. In evidence mode, code searches only cited retrieved passages, considers bounded full passages/sentences/bullets, and requires each selected quote to occur on a manifest-pinned original PDF page. It selects spans covering recognized answer quantities, creates typed machine statements and then runs the literal checker. No quote, unsupported unit or missing numeric support is guessed to make an answer pass.

Automatically extracted claims use `field=other`, `population=Not inferred` and a source/page context. They record numeric/source fidelity, not a medically inferred population or assessment-time relationship. The rule-based conflict mechanism remains conservative within explicit scopes; it is not comprehensive cross-protocol contradiction detection. The semantic verifier still sees the question, draft and source context and can reject a numerically faithful but irrelevant assertion.

The parser remains a bounded grammar. It does not implement arbitrary medical units, unit conversion, OCR reconstruction or independent clinical reasoning. Complex unsupported expressions can still cause abstention. Passing checks is not a guarantee of clinical truth, and the same model is still used for semantic analysis/verification.

## Admission and deployment

For direct localhost use, no server key is required unless one is configured. For reverse-proxy/container or remote creation, configure `API_ACCESS_KEY` privately and enter it in the UI's **Server access key** field. The UI holds that key in memory; it is not saved in local storage. HTTP uses `X-Analyst-Key`; a direct new WebSocket question uses the `access_key` message field. Saved run capabilities continue to protect read, resume, review and delete independently. Do not use a run capability as the server key or put either secret in URLs/reports.

Use a long randomly generated key configured through private environment management. An empty key does not grant remote creation. Peer admission uses the actual connection peer and does not trust spoofable forwarded-address headers. A trusted reverse proxy therefore needs the configured key even when its users are on the same machine. Compose passes `API_ACCESS_KEY` to the backend and mounts the original-source manifest at the configured location.

This is shared-key admission, not an account or multi-tenant authorization system. Authenticated clients still share a global history limit. Per-user quotas, production body/connection/rate limits, identity integration, secret rotation, TLS termination and distributed workers need additional work for a public service. The nginx test exercised the real container with the actual config/assets against host FastAPI and a native-checkpoint graph fixture; it did not build/run the complete backend/Qdrant Compose deployment.

## Run and verify

Install the locked Python dependencies and frontend dependencies. Frontend tooling now requires Node **22.15 or newer**; the frontend Docker build uses Node 22. Prepared local v3 corpus/model caches and an installed local `llama3:latest` are still required. In separate terminals from the repository root:

```sh
sh backend/scripts/serve_parallel_ollama.sh
sh backend/scripts/run_v6.sh serve
npm --prefix frontend run dev
```

Open `http://localhost:3000`. The profile retains v3 retrieval and enables repaired evidence mode, using local port 11435 and a separate `data/workflow-runs-v6.sqlite3`. CPU option: `INFERENCE_DEVICE=cpu sh backend/scripts/run_v6.sh serve`. Neither the real `.env` nor the original Ollama server on 11434 is changed.

Run offline acceptance checks:

```sh
sh backend/scripts/run_v6.sh verify
```

Reproduce the model check in the same local v3 model/retrieval environment with `python -m evaluation.runtime_v6`; it writes a local diagnostic under `data/`. Reproduce the nginx integration with `python -m evaluation.deployment_v6` after building frontend assets and starting Docker; it uses the pinned nginx image, starts a temporary container and host API, and removes its container afterwards. These commands must run in a suitable local execution context with the cached models/GPU or Docker permissions.

The checkpoint fingerprint now includes the v6 implementation version, remote Qdrant endpoint and original-source paths. Do not resume unfinished v5 work under incompatible v6 logic: retain the old database/archive and use the matching old implementation if necessary. The v6 startup script selects a new database rather than resetting old history.

## Verification and limits

[Acceptance report](verification-v6.json): **146 backend tests passed**, dependency consistency, Python compilation, frontend production build/type checking, Compose syntax and staged/unstaged whitespace checks passed. Zero legacy environment files remain tracked, and local files were preserved. Baseline validator checked 112 protected artifacts; all pre-v6 documentation report hashes were also preserved. Cloud ledger stays **20 reserved pages / four historical documents**, upload budget **zero**.

[Final real-model evidence](runtime-evidence-v6.json): four existing development questions produced **4/4 verifier-supported answers**, all with passing original-source/numeric checks. The first question also exercised socket disconnect during analysis, background completion and replay through the upgraded webpack proxy. The other questions used concurrent batch execution. Wrong-token access was rejected; temporary owned runs were deleted.

This is a small development check, not an independent accuracy estimate. Intermediate diagnostics are retained: [initial](runtime-evidence-v6-initial.json), [intermediate](runtime-evidence-v6-intermediate.json), and [first deterministic-extraction check](runtime-evidence-v6-extraction-initial.json). They include abstentions and show why the changes were needed; do not select only the final four examples to claim broad quality. No heldout/fresh labels were used to tune these fixes. Further work needs a frozen coverage/error evaluation across more questions and independent annotations.

[nginx integration evidence](deployment-verification-v6.json) covers the actual proxy and admission/owned-operation routes, with no LLM calls or cloud uploads. The dependency audit returned **zero known npm advisories** after migration, including development dependencies; this does not prove the project or container OS is vulnerability-free. Earlier OSV Python audit results remain historical.

Browser visual interaction, full backend/Qdrant container deployment, broad adversarial prompt-injection testing and public multi-user load tests remain unverified. Historical v3 40.68% latency reduction and 2.17× concurrent speedup remain unchanged archival measurements, not new v6 performance results. **95% retrieval precision remains unsupported.**

The v6 implementation and cleanup are prepared locally. Git-index deletions remove only the legacy tracked environment, not local files. No automatic commit/push was performed in this repair turn.
