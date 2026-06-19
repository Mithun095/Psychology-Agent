"""
One-shot RAG ingestion entrypoint.

Runs BOTH ingestion pipelines in order — counseling Q/A (JSONL) then the
psychology PDFs — into the same Pinecone index, and prints a final status
summary so you can confirm vectors actually landed.

Usage:
    cd server/brain && python -m rag.ingest_all
"""

from .ingestion import ingest_all_data
from .pdf_ingestion import ingest_pdfs
from .config import check_pinecone_status


def main() -> dict:
    print("=" * 60)
    print("📚 Full RAG Ingestion (counseling JSONL + PDFs)")
    print("=" * 60)

    ingest_all_data()
    ingest_pdfs()

    status = check_pinecone_status()
    print("=" * 60)
    print(
        "✓ Ingestion run complete. "
        f"configured={status.get('configured')} "
        f"connected={status.get('connected')} "
        f"index_exists={status.get('index_exists')} "
        f"vector_count={status.get('vector_count')}"
    )
    print("=" * 60)
    return status


if __name__ == "__main__":
    main()
