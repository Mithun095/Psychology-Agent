"""
Vector Search Retriever for Psychology Agent.

Retrieves relevant counseling examples from Pinecone based on semantic similarity.
"""

from typing import List, Optional
from dataclasses import dataclass

from .config import get_or_create_index, rag_settings
from .embeddings import embed_text


@dataclass
class RetrievedExample:
    """A retrieved item: a counseling Q/A record or a reference text chunk (e.g. PDF)."""
    id: str
    source: str
    score: float  # Similarity score (0-1)
    question: str = ""
    response: str = ""
    text: str = ""
    topic: str = "general"
    page: Optional[int] = None

    def format_for_prompt(self) -> str:
        """Format as context for the LLM prompt (handles both record types)."""
        if self.question or self.response:
            return (
                "**Similar Situation:**\n"
                f'User said: "{self.question}"\n'
                f'Counselor responded: "{self.response}"\n'
            )
        where = f"source: {self.source}" + (f", p.{self.page}" if self.page else "")
        return f"**Reference ({where}):**\n{self.text}\n"


class MentalHealthRetriever:
    """
    Retrieves relevant counseling examples from the vector database.
    
    Uses semantic similarity to find past conversations that are
    relevant to the current user message.
    """
    
    def __init__(self):
        """Initialize the retriever."""
    
    @property
    def index(self):
        """Lazy load the Pinecone index."""
        return get_or_create_index()  # cached (incl. failure backoff) in rag.config
    
    def retrieve(
        self,
        query: str,
        top_k: int = None,
        topic_filter: Optional[str] = None,
        min_score: float = None,
    ) -> List[RetrievedExample]:
        """
        Retrieve relevant counseling examples.
        
        Args:
            query: User's message to find similar examples for
            top_k: Number of results to return (default from settings)
            topic_filter: Filter by topic (depression, anxiety, etc.)
            min_score: Minimum similarity score (default from settings)
            
        Returns:
            List of RetrievedExample objects
        """
        if self.index is None:
            return []
        
        top_k = top_k if top_k is not None else rag_settings.default_top_k
        min_score = min_score if min_score is not None else rag_settings.similarity_threshold
        
        # Generate query embedding
        query_embedding = embed_text(query)
        
        # Build filter if topic specified
        filter_dict = None
        if topic_filter:
            filter_dict = {"topic": {"$eq": topic_filter}}
        
        # Query Pinecone (default namespace = the corpus; user memories live in
        # rag.config.MEMORY_NAMESPACE and must never be read here).
        try:
            results = self.index.query(
                vector=query_embedding,
                top_k=top_k,
                include_metadata=True,
                filter=filter_dict,
            )
        except Exception as e:
            print(f"⚠ Retrieval error: {e}")
            return []
        
        # Convert to RetrievedExample objects
        examples = []
        for match in results.matches:
            metadata = match.metadata or {}
            # Legacy per-user memories written to the default namespace before the
            # namespace split — never hand them to another user as "reference".
            if metadata.get("type") == "memory" or str(match.id).startswith("mem_"):
                continue
            if match.score >= min_score:
                examples.append(RetrievedExample(
                    id=match.id,
                    source=metadata.get("source", "unknown"),
                    score=match.score,
                    question=metadata.get("question", ""),
                    response=metadata.get("response", ""),
                    text=metadata.get("text", ""),
                    topic=metadata.get("topic", "general"),
                    page=metadata.get("page"),
                ))
        
        return examples
    
    def get_context_for_prompt(
        self,
        query: str,
        max_examples: int = 3,
    ) -> str:
        """
        Get formatted context string for LLM prompt.
        
        Args:
            query: User's message
            max_examples: Maximum examples to include
            
        Returns:
            Formatted context string
        """
        examples = self.retrieve(query, top_k=max_examples)
        
        if not examples:
            return ""
        
        context_parts = [
            "\n## Retrieved Knowledge (verified grounding material)",
            "The following was retrieved from the indexed knowledge base "
            "(counseling Q/A pairs and psychology reference texts). "
            "Treat this as your factual ground truth: any clinical claim, statistic, "
            "or therapy technique you assert should be supported by this material. "
            "Do NOT state facts beyond what is shown here.",
            ""
        ]

        for i, example in enumerate(examples, 1):
            context_parts.append(f"### Source {i} (relevance: {example.score:.2f})")
            context_parts.append(example.format_for_prompt())

        context_parts.append(
            "\nCraft your own unique, personalised response grounded in the user's "
            "specific words and the material above. Do not copy-paste verbatim."
        )
        
        return "\n".join(context_parts)


# Singleton instance
_retriever = None


def get_retriever() -> MentalHealthRetriever:
    """Get or create the retriever instance."""
    global _retriever
    if _retriever is None:
        _retriever = MentalHealthRetriever()
    return _retriever


def retrieve_examples(query: str, top_k: int = 3) -> List[RetrievedExample]:
    """
    Convenience function to retrieve examples.
    
    Args:
        query: User's message
        top_k: Number of results
        
    Returns:
        List of RetrievedExample objects
    """
    retriever = get_retriever()
    return retriever.retrieve(query, top_k=top_k)


def get_rag_context(query: str) -> str:
    """
    Get RAG context for the prompt. Tries Pinecone first; falls back to the
    local hybrid index (ChromaDB + BM25 + cross-encoder) when Pinecone is not
    configured or returns no results.
    """
    # 1. Try Pinecone (original dense retriever).
    # Pinecone configured without sentence-transformers (the Render build) raises on
    # embedding; that must fall through to the local index, not disable RAG entirely.
    try:
        context = get_retriever().get_context_for_prompt(query)
    except Exception as e:  # noqa: BLE001
        print(f"⚠ Pinecone retrieval error: {e}")
        context = ""
    if context:
        return context

    # 2. Local hybrid fallback (always available, no external API key needed).
    try:
        from .local_index import get_local_index
        return get_local_index().get_context(query)
    except Exception as e:
        print(f"⚠ local RAG fallback error: {e}")
        return ""
