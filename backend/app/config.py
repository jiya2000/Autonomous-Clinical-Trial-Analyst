from pydantic import Field, SecretStr
from typing import Literal
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    vllm_url: str = "http://localhost:11434/v1"
    llm_model: str = "tinyllama"
    llm_timeout: float = Field(default=120, gt=0)
    api_access_key: SecretStr | None = None
    original_pdf_root: Path = Path(__file__).resolve().parents[2] / "data/protocols"
    source_manifest_path: Path = Path(__file__).resolve().parents[2] / "docs/source-corpus.json"
    evidence_verification: bool = False
    evidence_max_tokens: int = Field(default=1536, ge=256, le=4096)
    workflow_db_path: Path = Path(__file__).resolve().parents[2] / "data" / "workflow-runs-v5.sqlite3"
    workflow_max_runs: int = Field(default=256, ge=1, le=10000)
    workflow_lease_seconds: int = Field(default=30, ge=10, le=300)
    llm_structured_analysis: bool = False
    llm_max_tokens: int = Field(default=512, ge=64, le=4096)
    llama_cloud_api_key: SecretStr | None = None
    llama_cloud_page_budget: int = Field(default=0, ge=0, le=20)
    llama_cloud_max_document_pages: int = Field(default=10, ge=1, le=10)
    llama_cloud_budget_ledger: Path = Path(__file__).resolve().parents[2] / 'data' / 'llamaparse-usage.sqlite3'
    qdrant_url: str = "http://localhost:6333"
    qdrant_path: str | None = None
    qdrant_api_key: str | None = None
    clinical_collection: str = "clinical_protocols_v2"
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    reranker_model: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"
    retrieval_candidates: int = Field(default=20, ge=5)
    retrieval_strip_nct: bool = False
    retrieval_hybrid: bool = False
    retrieval_local_exact: bool = False
    retrieval_filter_noise: bool = False
    retrieval_reranker_batch_size: int = Field(default=32, ge=1, le=128)
    inference_device: Literal["cpu", "mps", "cuda"] | None = None
    local_inference_threads: int = Field(default=0, ge=0, le=16)
    retrieval_top_k: int = Field(default=5, ge=1, le=20)
    retrieval_cache_size: int = Field(default=256, ge=0)
    retrieval_cache_ttl: float = Field(default=300, gt=0)
    workflow_concurrency: int = Field(default=4, ge=1, le=16)
    ingestion_concurrency: int = Field(default=3, ge=1, le=8)
    max_batch_queries: int = Field(default=32, ge=1, le=100)
    cors_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]


settings = Settings()
