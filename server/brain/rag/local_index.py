"""
Local hybrid RAG index: ChromaDB (dense) + BM25 (sparse) + cross-encoder reranking.

Corpus: data/processed/conversations.jsonl (~840 counseling Q/A pairs)
        data/processed/mh_knowledge.jsonl  (evidence-based mental health knowledge)
        data/pdf's/*.pdf                   (psychology textbooks, chunked)

All heavy work is synchronous — callers must use asyncio.to_thread().

On first startup:
  - ChromaDB builds a persistent index (saved to rag/chroma_db/).
  - BM25 is rebuilt in-memory from the corpus (fast, <1s for 840 docs).
  - Cross-encoder is loaded lazily on first reranking call.
"""

import heapq
import json
import logging
import os
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
_RAG_DIR = Path(__file__).parent
_BRAIN_DIR = _RAG_DIR.parent
_CHROMA_PATH = _RAG_DIR / "chroma_db"
_CORPUS_CONVS = _BRAIN_DIR / "data" / "processed" / "conversations.jsonl"
_CORPUS_KG = _BRAIN_DIR / "data" / "processed" / "mh_knowledge.jsonl"
_PDF_DIR = _BRAIN_DIR / "data" / "pdf's"

# Reranker model (ms-marco cross-encoder — sentence-transformers, CPU-friendly).
_RERANKER_MODEL = "cross-encoder/ms-marco-MiniLM-L-6-v2"

# ChromaDB collection name.
_COLLECTION = "mh_corpus_v1"

# RRF k constant.
_RRF_K = 60


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------
@dataclass
class RawDoc:
    doc_id: str
    text: str          # combined text for embedding / BM25 tokenisation
    question: str = ""
    response: str = ""
    topic: str = "general"
    source: str = ""
    page: Optional[int] = None


@dataclass
class Hit:
    doc_id: str
    question: str
    response: str
    topic: str
    source: str
    page: Optional[int]
    dense_rank: int = 9999
    sparse_rank: int = 9999
    ce_score: float = 0.0

    @property
    def rrf_score(self) -> float:
        return 1.0 / (_RRF_K + self.dense_rank) + 1.0 / (_RRF_K + self.sparse_rank)


# ---------------------------------------------------------------------------
# Corpus loading
# ---------------------------------------------------------------------------
def _load_jsonl(path: Path) -> List[dict]:
    if not path.exists():
        return []
    docs = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    docs.append(json.loads(line))
                except json.JSONDecodeError:
                    pass
    return docs


def _load_pdf_chunks(pdf_dir: Path) -> List[RawDoc]:
    """Chunk PDFs into ~500-char paragraphs using PyMuPDF."""
    chunks: List[RawDoc] = []
    if not pdf_dir.exists():
        return chunks
    try:
        import fitz  # PyMuPDF
    except ImportError:
        logger.warning("PyMuPDF not installed — PDFs will not be indexed")
        return chunks

    for pdf_path in sorted(pdf_dir.glob("*.pdf")):
        try:
            doc = fitz.open(str(pdf_path))
            for page_num, page in enumerate(doc, start=1):
                text = page.get_text("text")
                # Split by double newline into paragraphs; drop tiny fragments.
                for para in text.split("\n\n"):
                    para = para.strip()
                    if len(para) < 80:
                        continue
                    # Chunk into ~500-char pieces to stay within embedding window.
                    for i in range(0, len(para), 500):
                        chunk = para[i : i + 500].strip()
                        if len(chunk) < 60:
                            continue
                        chunks.append(RawDoc(
                            doc_id=f"pdf:{pdf_path.stem}:p{page_num}:c{i}",
                            text=chunk,
                            question="",
                            response=chunk,
                            topic="psychology_reference",
                            source=pdf_path.name,
                            page=page_num,
                        ))
        except Exception as e:
            logger.warning("PDF read error (%s): %s", pdf_path.name, e)

    return chunks


def _build_corpus() -> List[RawDoc]:
    docs: List[RawDoc] = []

    # Conversation Q/A pairs.
    for d in _load_jsonl(_CORPUS_CONVS):
        q = str(d.get("question", "")).strip()
        r = str(d.get("response", "")).strip()
        if not q and not r:
            continue
        docs.append(RawDoc(
            doc_id=f"conv:{d.get('id', len(docs))}",
            text=f"{q} {r}",
            question=q,
            response=r,
            topic=str(d.get("topic", "general")),
            source=str(d.get("source", "counseling_corpus")),
        ))

    # MH knowledge base.
    for d in _load_jsonl(_CORPUS_KG):
        q = str(d.get("question", d.get("title", ""))).strip()
        r = str(d.get("response", d.get("content", ""))).strip()
        if not r:
            continue
        docs.append(RawDoc(
            doc_id=f"kg:{d.get('id', len(docs))}",
            text=f"{q} {r}",
            question=q,
            response=r,
            topic=str(d.get("topic", "knowledge")),
            source=str(d.get("source", "mh_knowledge")),
        ))

    # PDF chunks.
    docs.extend(_load_pdf_chunks(_PDF_DIR))

    return docs


# ---------------------------------------------------------------------------
# Index class
# ---------------------------------------------------------------------------
class LocalHybridIndex:
    """BM25 + ChromaDB dense retrieval, merged via RRF, reranked by cross-encoder."""

    def __init__(self):
        self._corpus: List[RawDoc] = []
        self._id_to_doc: Dict[str, RawDoc] = {}
        self._chroma = None
        self._bm25 = None
        self._reranker = None
        self._reranker_tried = False
        self._ready = False
        self._ready_lock = threading.Lock()

    # ------------------------------------------------------------------
    # Initialisation (lazy; locked so concurrent first calls build once)
    # ------------------------------------------------------------------
    def _ensure_ready(self):
        if self._ready:
            return
        with self._ready_lock:
            if self._ready:
                return
            corpus = _build_corpus()
            self._corpus = corpus
            self._id_to_doc = {d.doc_id: d for d in corpus}
            logger.info("LocalHybridIndex: loaded %d documents", len(corpus))
            self._init_chroma(corpus)
            self._init_bm25(corpus)
            self._ready = True

    def _init_chroma(self, corpus: List[RawDoc]):
        # No raw corpus (e.g. a deploy where data/ is not shipped) can still mean a
        # shipped, already-built chroma_db — open it rather than skipping dense retrieval.
        if not corpus and not _CHROMA_PATH.exists():
            return
        try:
            import chromadb
            from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction

            _CHROMA_PATH.mkdir(parents=True, exist_ok=True)
            client = chromadb.PersistentClient(path=str(_CHROMA_PATH))
            ef = SentenceTransformerEmbeddingFunction(model_name="all-MiniLM-L6-v2")
            col = client.get_or_create_collection(
                name=_COLLECTION,
                embedding_function=ef,
                metadata={"hnsw:space": "cosine"},
            )

            if col.count() == 0 and not corpus:
                logger.warning("ChromaDB: no persisted index and no corpus to build one")
                return
            # Embed only what the index lacks: everything on the first build, the rest of a
            # build that was interrupted (Ctrl+C / killed on first boot), or new corpus docs.
            have = set(col.get(include=[])["ids"]) if corpus else set()
            todo = [d for d in corpus if d.doc_id not in have]
            if todo:
                ids, texts, metas = [], [], []
                for d in todo:
                    ids.append(d.doc_id)
                    texts.append(d.text[:2000])  # keep within embedding limit
                    metas.append({
                        "question": d.question[:500],
                        "response": d.response[:500],
                        "topic": d.topic,
                        "source": d.source,
                        "page": d.page or -1,
                    })
                for i in range(0, len(ids), 200):
                    col.add(
                        ids=ids[i : i + 200],
                        documents=texts[i : i + 200],
                        metadatas=metas[i : i + 200],
                    )
                logger.info("ChromaDB: ingested %d documents into '%s' (%d total)", len(ids), _COLLECTION,
                            col.count())
            else:
                logger.info("ChromaDB: using persisted index (%d docs)", col.count())

            self._chroma = col
        except ImportError:
            logger.warning("chromadb not installed — dense retrieval disabled (run: pip install chromadb)")
        except Exception as e:
            logger.error("ChromaDB init error: %s", e)

    def _init_bm25(self, corpus: List[RawDoc]):
        if not corpus:
            return
        try:
            from rank_bm25 import BM25Okapi

            tokenized = [d.text.lower().split() for d in corpus]
            self._bm25 = BM25Okapi(tokenized)
            logger.info("BM25: indexed %d documents", len(corpus))
        except ImportError:
            logger.warning("rank-bm25 not installed — sparse retrieval disabled (run: pip install rank-bm25)")
        except Exception as e:
            logger.error("BM25 init error: %s", e)

    def _load_reranker(self):
        # Try once: without sentence-transformers (production) a per-query retry re-scans
        # sys.path for the missing module and logs a warning on every turn.
        if self._reranker is not None or self._reranker_tried:
            return
        self._reranker_tried = True
        try:
            from sentence_transformers import CrossEncoder

            self._reranker = CrossEncoder(_RERANKER_MODEL, max_length=512)
            logger.info("Cross-encoder loaded: %s", _RERANKER_MODEL)
        except Exception as e:
            logger.warning("Cross-encoder unavailable: %s", e)

    # ------------------------------------------------------------------
    # Retrieval
    # ------------------------------------------------------------------
    def retrieve(self, query: str, top_k: int = 5) -> List[Hit]:
        self._ensure_ready()
        if not self._corpus and not self._chroma:
            return []

        candidates: Dict[str, Hit] = {}
        pool = top_k * 3  # retrieve more, then rerank down to top_k

        # --- Dense (ChromaDB) ---
        if self._chroma:
            try:
                n = min(pool, self._chroma.count())
                if n > 0:
                    res = self._chroma.query(query_texts=[query], n_results=n)
                    for rank, (did, meta) in enumerate(
                        zip(res["ids"][0], res["metadatas"][0])
                    ):
                        h = candidates.setdefault(
                            did,
                            Hit(
                                doc_id=did,
                                question=meta.get("question", ""),
                                response=meta.get("response", ""),
                                topic=meta.get("topic", "general"),
                                source=meta.get("source", ""),
                                page=meta.get("page", -1) or None,
                            ),
                        )
                        h.dense_rank = rank
            except Exception as e:
                logger.warning("ChromaDB query error: %s", e)

        # --- Sparse (BM25) ---
        if self._bm25:
            try:
                scores = self._bm25.get_scores(query.lower().split())
                top_idx = heapq.nlargest(pool, range(len(scores)), key=scores.__getitem__)
                for rank, idx in enumerate(top_idx):
                    d = self._corpus[idx]
                    h = candidates.setdefault(
                        d.doc_id,
                        Hit(
                            doc_id=d.doc_id,
                            question=d.question,
                            response=d.response,
                            topic=d.topic,
                            source=d.source,
                            page=d.page,
                        ),
                    )
                    h.sparse_rank = rank
            except Exception as e:
                logger.warning("BM25 query error: %s", e)

        if not candidates:
            return []

        # --- RRF merge ---
        merged = sorted(candidates.values(), key=lambda h: -h.rrf_score)[:pool]

        # --- Cross-encoder reranking (if available) ---
        if len(merged) > 1:
            try:
                self._load_reranker()
                if self._reranker:
                    pairs = [(query, f"{h.question} {h.response}") for h in merged]
                    ce_scores = self._reranker.predict(pairs)
                    for h, s in zip(merged, ce_scores):
                        h.ce_score = float(s)
                    merged.sort(key=lambda h: -h.ce_score)
            except Exception as e:
                logger.warning("Cross-encoder reranking error: %s", e)

        return merged[:top_k]

    def get_context(self, query: str, top_k: int = 3) -> str:
        hits = self.retrieve(query, top_k=top_k)
        if not hits:
            return ""

        parts = [
            "\n## Retrieved Knowledge (grounding material)",
            "Use the following retrieved examples to inform your reply. "
            "If you cite a specific claim, note it as 'from retrieved examples'.",
            "",
        ]
        for i, h in enumerate(hits, 1):
            label = f"Example {i} [topic: {h.topic}"
            if h.source:
                label += f" · source: {h.source}"
            if h.page and h.page > 0:
                label += f" · p.{h.page}"
            label += "]"
            parts.append(f"### {label}")
            if h.question:
                parts.append(f'Situation: "{h.question}"')
            if h.response:
                parts.append(f'Response: "{h.response}"')
            parts.append("")

        parts.append(
            "Craft your own unique, personalised response grounded in the user's "
            "specific words. Don't copy-paste these examples verbatim."
        )
        return "\n".join(parts)


# ---------------------------------------------------------------------------
# Singleton accessor
# ---------------------------------------------------------------------------
_index: Optional[LocalHybridIndex] = None


def get_local_index() -> LocalHybridIndex:
    global _index
    if _index is None:
        _index = LocalHybridIndex()
    return _index
