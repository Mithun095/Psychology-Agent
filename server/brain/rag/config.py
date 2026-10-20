"""
RAG Configuration for Psychology Agent.

Configures Pinecone vector database connection and index settings.
"""

import os
import threading
import time
from typing import Optional
from functools import lru_cache

from pydantic_settings import BaseSettings

# Absolute path to the repo-root .env.
# config.py lives at server/brain/rag/config.py — 4 dirname calls reach the project root.
_ROOT_ENV = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))),
    ".env",
)


class RAGSettings(BaseSettings):
    """RAG configuration settings."""
    
    # Pinecone
    pinecone_api_key: Optional[str] = None
    pinecone_index_name: str = "psychology-agent-384"
    pinecone_cloud: str = "aws"
    pinecone_region: str = "us-east-1"
    
    # Embeddings - all-MiniLM-L6-v2 produces 384 dimensions
    embedding_model: str = "all-MiniLM-L6-v2"  # Sentence-transformers model
    embedding_dimension: int = 384  # Dimension for all-MiniLM-L6-v2
    
    # Retrieval
    default_top_k: int = 5
    similarity_threshold: float = 0.3
    
    class Config:
        env_file = _ROOT_ENV
        env_file_encoding = "utf-8"
        extra = "ignore"


@lru_cache()
def get_rag_settings() -> RAGSettings:
    """Get cached RAG settings."""
    return RAGSettings()


rag_settings = get_rag_settings()

# Per-user long-term memories live in their own namespace so corpus retrieval (which
# queries the default namespace) can never surface one user's memories to another.
MEMORY_NAMESPACE = "memories"

_warned: set = set()


def _warn_once(msg: str) -> None:
    if msg not in _warned:
        _warned.add(msg)
        print(msg)


def get_pinecone_client():
    """
    Get Pinecone client instance.
    
    Returns:
        Pinecone client or None if not configured
    """
    if not rag_settings.pinecone_api_key:
        _warn_once("⚠ Pinecone API key not configured. Set PINECONE_API_KEY in .env")
        return None
    
    try:
        from pinecone import Pinecone
        
        pc = Pinecone(api_key=rag_settings.pinecone_api_key)
        return pc
    except ImportError:
        _warn_once("⚠ pinecone not installed. Run: pip install pinecone")
        return None
    except Exception as e:
        _warn_once(f"⚠ Error connecting to Pinecone: {e}")
        return None


_INDEX_RETRY_SECONDS = 300
_index_cache = None
_index_failed_at = 0.0
_index_lock = threading.Lock()


def get_or_create_index():
    """
    Shared, cached Pinecone index handle. A failure is cached for
    _INDEX_RETRY_SECONDS so per-request callers don't re-hit Pinecone (and re-log).

    Returns:
        Pinecone index or None if not available
    """
    global _index_cache, _index_failed_at
    with _index_lock:
        if _index_cache is not None:
            return _index_cache
        if time.time() - _index_failed_at < _INDEX_RETRY_SECONDS:
            return None
        _index_cache = _connect_index()
        if _index_cache is None:
            _index_failed_at = time.time()
        return _index_cache


def _connect_index():
    pc = get_pinecone_client()
    if not pc:
        return None
    
    try:
        # Check if index exists
        existing_indexes = pc.list_indexes()
        index_names = [idx.name for idx in existing_indexes]
        
        if rag_settings.pinecone_index_name not in index_names:
            # Create new index
            print(f"Creating Pinecone index: {rag_settings.pinecone_index_name}")
            
            from pinecone import ServerlessSpec
            
            pc.create_index(
                name=rag_settings.pinecone_index_name,
                dimension=rag_settings.embedding_dimension,
                metric="cosine",
                spec=ServerlessSpec(
                    cloud=rag_settings.pinecone_cloud,
                    region=rag_settings.pinecone_region
                )
            )
            print(f"✓ Created index: {rag_settings.pinecone_index_name}")
        
        # Get index
        index = pc.Index(rag_settings.pinecone_index_name)
        return index
        
    except Exception as e:
        _warn_once(f"⚠ Error with Pinecone index: {e}")
        return None


def check_pinecone_status() -> dict:
    """
    Check Pinecone connection and index status.
    
    Returns:
        Status dictionary
    """
    status = {
        "configured": bool(rag_settings.pinecone_api_key),
        "connected": False,
        "index_exists": False,
        "vector_count": 0,
    }
    
    if not status["configured"]:
        return status
    
    try:
        pc = get_pinecone_client()
        if pc:
            status["connected"] = True
            
            # Check index
            existing_indexes = pc.list_indexes()
            index_names = [idx.name for idx in existing_indexes]
            
            if rag_settings.pinecone_index_name in index_names:
                status["index_exists"] = True
                index = pc.Index(rag_settings.pinecone_index_name)
                stats = index.describe_index_stats()
                status["vector_count"] = stats.total_vector_count
    except Exception as e:
        status["error"] = str(e)
    
    return status
