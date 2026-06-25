import uuid
from datetime import datetime
from typing import List, Optional

from core.config import settings
from brain.rag.embeddings import embed_text
from brain.rag.config import get_or_create_index
from core import trace

class MemoryRetriever:
    def __init__(self):
        self._index = None

    @property
    def index(self):
        if self._index is None:
            self._index = get_or_create_index()
        return self._index

    def store_memory(self, user_id: str, text: str):
        """Embed and store a key fact or user summary."""
        if not self.index or not user_id or not text.strip():
            return
            
        mem_id = f"mem_{user_id}_{uuid.uuid4()}"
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
                    }]
                )
        except Exception as e:
            print(f"⚠ Memory store error: {e}")

    def retrieve_memories(self, user_id: str, query: str, top_k: int = 3) -> List[str]:
        """Fetch past context relevant to the current query."""
        if not self.index or not user_id or not query.strip():
            return []
            
        try:
            with trace.label("memory.retrieve"):
                embedding = embed_text(query)
                results = self.index.query(
                    vector=embedding,
                    top_k=top_k,
                    include_metadata=True,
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

memory_store = MemoryRetriever()
