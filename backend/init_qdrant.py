"""Initialize the same collection schema used by ingestion and retrieval."""
from app.retrieval import ensure_collection

if __name__ == '__main__':
    ensure_collection()
    print('Qdrant collection ready. Ingest records or protocol PDFs next.')
