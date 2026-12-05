# Resume wording supported by v3 evidence

Autonomous Clinical Trial Analyst — LangGraph, FastAPI, Qdrant, LlamaParse

- Built a three-agent clinical-document analysis system with LangGraph and FastAPI, indexing 150 public protocol PDFs covering 10,775 pages through bounded concurrent ingestion.
- Implemented Qdrant semantic retrieval, BM25 fusion and a capped LlamaParse/local ingestion pipeline; reduced uncached median retrieval latency by 40.7% in a paired 12-question local benchmark.
- Achieved 2.17× median speedup for four concurrent question workflows over three timing rounds, with schema-checked source citations and WebSocket workflow/agent monitoring.

The exact 95% precision statement is not supported. The fresh 12-question,
AI-reviewed evaluation measured 56.67% P@5 and 100% top-one relevance. If included,
state that test size and metric explicitly; do not present it as general clinical
accuracy. The 2.17× measurement is question-workflow throughput, not PDF-ingestion
speed or parallel execution of dependent agents within one question.
