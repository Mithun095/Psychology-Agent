import uuid
from datetime import datetime
from typing import List

from core.config import settings
from rag.embeddings import embed_text
from rag.config import get_or_create_index, MEMORY_NAMESPACE
from core import trace


def _memory_id_prefix(user_id: str) -> str:
    # user ids are Mongo ObjectIds (hex, no "_"), so this prefix is unique per user.
    return f"mem_{user_id}_"


def list_ids(index, prefix: str, namespace: str) -> List[str]:
    """All vector ids with `prefix` (handles both SDK shapes: id lists / ListResponse pages)."""
    ids: List[str] = []
    for page in index.list(prefix=prefix, namespace=namespace):
        ids.extend(getattr(v, "id", v) for v in getattr(page, "vectors", page))
    return ids


class MemoryRetriever:
    """Per-user long-term memory in Pinecone's MEMORY_NAMESPACE (never the corpus namespace)."""

    _disabled_logged = False

    @property
    def index(self):
        index = get_or_create_index()  # cached, with failure backoff, in rag.config
        if index is None and not MemoryRetriever._disabled_logged:
            MemoryRetriever._disabled_logged = True
            print("⚠ long-term memory disabled (no Pinecone index available)")
        return index

    def store_memory(self, user_id: str, text: str):
        """Embed and store a key fact or user summary."""
        if not user_id or not text.strip() or not self.index:
            return

        mem_id = f"{_memory_id_prefix(user_id)}{uuid.uuid4()}"
        try:
            with trace.label("memory.store"):
                embedding = embed_text(text)
                self.index.upsert(
                    vectors=[{
                        "id": mem_id,
                        "values": embedding,
                        "metadata": {
                            "type": "memory",
                            "user_id": user_id,
                            "text": text,
                            "created_at": datetime.utcnow().isoformat()
                        }
                    }],
                    namespace=MEMORY_NAMESPACE,
                )
        except Exception as e:
            print(f"⚠ Memory store error: {e}")

    def retrieve_memories(self, user_id: str, query: str, top_k: int = 3) -> List[str]:
        """Fetch past context relevant to the current query."""
        if not user_id or not query.strip() or not self.index:
            return []

        try:
            with trace.label("memory.retrieve"):
                embedding = embed_text(query)
                results = self.index.query(
                    vector=embedding,
                    top_k=top_k,
                    include_metadata=True,
                    namespace=MEMORY_NAMESPACE,
                    filter={
                        "type": {"$eq": "memory"},
                        "user_id": {"$eq": user_id}
                    }
                )

            memories = []
            for match in results.matches:
                if match.score >= 0.4:  # Reasonable threshold for semantic similarity
                    memories.append(match.metadata.get("text", ""))

            return memories
        except Exception as e:
            print(f"⚠ Memory retrieval error: {e}")
            return []

    def delete_user_memories(self, user_id: str) -> int:
        """Delete every memory vector for a user (account deletion). Returns the count.

        Covers the memories namespace and legacy vectors in the default namespace.
        Deletes by id prefix (list() works on serverless, where delete-by-filter may
        not). Raises on Pinecone errors so the caller knows deletion did not complete;
        returns 0 when no index is configured (nothing was ever stored).
        """
        if not user_id or not self.index:
            return 0
        deleted = 0
        for ns in (MEMORY_NAMESPACE, ""):
            ids = list_ids(self.index, _memory_id_prefix(user_id), ns)
            for i in range(0, len(ids), 1000):
                self.index.delete(ids=ids[i:i + 1000], namespace=ns)
            deleted += len(ids)
        return deleted


memory_store = MemoryRetriever()


def delete_user_memories(user_id: str) -> int:
    """Module-level helper for the backend's account-deletion flow."""
    return memory_store.delete_user_memories(user_id)
