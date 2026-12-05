#!/bin/sh
# Local-only profile. Does not edit .env, upload PDFs or change baseline defaults.
set -eu
cd "$(dirname "$0")/.."
export QDRANT_PATH=../data/qdrant-v3
export HF_HOME=../.cache/huggingface
export HF_HUB_OFFLINE=1
export LLAMA_CLOUD_PAGE_BUDGET=0
export INFERENCE_DEVICE="${INFERENCE_DEVICE:-mps}"
export LOCAL_INFERENCE_THREADS=4
export LLM_MODEL=llama3:latest
export VLLM_URL=http://localhost:11435/v1
export LLM_MAX_TOKENS=256
case "${1:-serve}" in
  verify)
    export LLM_STRUCTURED_ANALYSIS=true
    .venv/bin/python -m evaluation.corpus_audit_v3
    .venv/bin/python -m evaluation.validate_v3
    exec .venv/bin/python -m evaluation.claims_v3 ;;
  benchmark-structured|live-structured|diagnostic-structured)
    export LLM_STRUCTURED_ANALYSIS=true
    exec .venv/bin/python -m evaluation.runtime_v3 "$1" ;;
  benchmark|benchmark-concise|live|diagnostic) exec .venv/bin/python -m evaluation.runtime_v3 "$1" ;;
  serve)
    export LLM_STRUCTURED_ANALYSIS=true
    export RETRIEVAL_CANDIDATES=60 RETRIEVAL_STRIP_NCT=true
    export RETRIEVAL_HYBRID=true RETRIEVAL_LOCAL_EXACT=true RETRIEVAL_FILTER_NOISE=true
    exec .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 ;;
  *) echo 'Usage: run_v3.sh [serve|verify|benchmark-structured|live-structured|diagnostic-structured]' >&2;exit 2 ;;
esac
