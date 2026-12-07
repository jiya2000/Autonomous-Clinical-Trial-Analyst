#!/bin/sh
# Evidence mode adds local checks/checkpoints; historical v3 benchmarks stay separate.
set -eu
cd "$(dirname "$0")/.."
export QDRANT_PATH=../data/qdrant-v3
export HF_HOME=../.cache/huggingface HF_HUB_OFFLINE=1
export LLAMA_CLOUD_PAGE_BUDGET=0
export INFERENCE_DEVICE="${INFERENCE_DEVICE:-mps}" LOCAL_INFERENCE_THREADS=4
export LLM_MODEL=llama3:latest VLLM_URL=http://localhost:11435/v1 LLM_MAX_TOKENS=256
export LLM_STRUCTURED_ANALYSIS=true EVIDENCE_VERIFICATION=true EVIDENCE_MAX_TOKENS=1536
export RETRIEVAL_CANDIDATES=60 RETRIEVAL_STRIP_NCT=true
export RETRIEVAL_HYBRID=true RETRIEVAL_LOCAL_EXACT=true RETRIEVAL_FILTER_NOISE=true
export WORKFLOW_DB_PATH=../data/workflow-runs-v6.sqlite3
case "${1:-serve}" in
  serve) exec .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 ;;
  verify) exec .venv/bin/python -m evaluation.validate_v6 ;;
  *) echo 'Usage: run_v6.sh [serve|verify]' >&2;exit 2 ;;
esac
