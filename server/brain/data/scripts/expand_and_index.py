"""
Full RAG data expansion and indexing pipeline.

Steps:
  1. Reprocess the raw HF data (3,512 records → conversations.jsonl)
  2. Download additional HuggingFace mental health datasets
  3. Rebuild ChromaDB local hybrid index (dense + BM25)
  4. Upsert all new vectors to Pinecone

Usage:
    cd server/brain && python -m data.scripts.expand_and_index
"""

import json
import sys
import os
import hashlib
from pathlib import Path
from typing import List, Dict

# Resolve paths
_SCRIPT_DIR = Path(__file__).parent
_DATA_DIR = _SCRIPT_DIR.parent
_RAW_DIR = _DATA_DIR / "raw"
_HF_DIR = _RAW_DIR / "huggingface"
_PROCESSED_DIR = _DATA_DIR / "processed"
_BRAIN_DIR = _DATA_DIR.parent

# Make brain importable
if str(_BRAIN_DIR) not in sys.path:
    sys.path.insert(0, str(_BRAIN_DIR))


# ────────────────────────────────────────────────────────────────────────────
# Helpers
# ────────────────────────────────────────────────────────────────────────────

TOPIC_KEYWORDS = {
    "anxiety": ["anxiety", "anxious", "worried", "worry", "panic", "nervous", "fear", "phobia"],
    "depression": ["depressed", "depression", "sad", "hopeless", "empty", "worthless", "numb", "no motivation"],
    "relationships": ["relationship", "partner", "boyfriend", "girlfriend", "marriage", "divorce", "breakup", "dating"],
    "stress": ["stress", "stressed", "overwhelmed", "pressure", "burnout", "overworked"],
    "grief": ["grief", "loss", "death", "died", "mourning", "passed away", "bereavement"],
    "trauma": ["trauma", "abuse", "ptsd", "assault", "violence", "flashback"],
    "self-esteem": ["self-esteem", "confidence", "inadequate", "not good enough", "failure", "self-worth"],
    "anger": ["angry", "anger", "rage", "furious", "frustrated", "irritable"],
    "loneliness": ["lonely", "alone", "isolated", "no friends", "abandoned", "disconnected"],
    "addiction": ["addiction", "addicted", "alcohol", "drugs", "substance", "gambling", "recovery"],
    "suicidal": ["suicidal", "suicide", "end my life", "don't want to live", "self-harm", "cutting"],
    "bipolar": ["bipolar", "manic", "mania", "mood swings"],
    "ocd": ["ocd", "obsessive", "compulsive", "intrusive thoughts"],
    "eating": ["eating disorder", "anorexia", "bulimia", "binge eating", "body image"],
}


def detect_topic(text: str) -> str:
    text_lower = text.lower()
    for topic, keywords in TOPIC_KEYWORDS.items():
        if any(kw in text_lower for kw in keywords):
            return topic
    return "general"


def clean_text(text: str) -> str:
    import re
    if not text:
        return ""
    return re.sub(r"\s+", " ", text).strip()


def make_id(text: str) -> str:
    return hashlib.md5(text.encode()).hexdigest()[:16]


# ────────────────────────────────────────────────────────────────────────────
# Step 1 — reprocess existing raw HF data (full 3,512 records)
# ────────────────────────────────────────────────────────────────────────────

def load_existing_hf() -> List[Dict]:
    path = _HF_DIR / "mental_health_counseling.jsonl"
    if not path.exists():
        print(f"  ⚠ Not found: {path}")
        return []
    records = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            try:
                d = json.loads(line)
                q = clean_text(d.get("question", ""))
                r = clean_text(d.get("response", ""))
                if len(q) > 20 and len(r) > 50:
                    records.append({
                        "id": d.get("id", make_id(q)),
                        "question": q,
                        "response": r,
                        "topic": detect_topic(q),
                        "source": "hf_amod",
                    })
            except Exception:
                pass
    print(f"  Loaded {len(records)} records from existing HF JSONL")
    return records


# ────────────────────────────────────────────────────────────────────────────
# Step 2 — download additional HuggingFace datasets
# ────────────────────────────────────────────────────────────────────────────

def download_hf_dataset(dataset_id: str, question_col: str, response_col: str,
                         source_tag: str, split: str = "train") -> List[Dict]:
    """Generic HF dataset downloader."""
    try:
        from datasets import load_dataset
        print(f"  Downloading {dataset_id}...")
        ds = load_dataset(dataset_id, split=split, trust_remote_code=True)
        records = []
        for i, row in enumerate(ds):
            q = clean_text(str(row.get(question_col, "")))
            r = clean_text(str(row.get(response_col, "")))
            if len(q) > 20 and len(r) > 50:
                records.append({
                    "id": f"{source_tag}_{i}",
                    "question": q,
                    "response": r,
                    "topic": detect_topic(q),
                    "source": source_tag,
                })
        print(f"    → {len(records)} usable records from {dataset_id}")
        return records
    except Exception as e:
        print(f"    ⚠ Could not load {dataset_id}: {e}")
        return []


def download_helio() -> List[Dict]:
    """Parse heliosbrahma/mental_health_chatbot_dataset (single 'text' column)."""
    import re
    try:
        from datasets import load_dataset
        print("  Downloading heliosbrahma/mental_health_chatbot_dataset...")
        ds = load_dataset("heliosbrahma/mental_health_chatbot_dataset", split="train")
        records = []
        for i, row in enumerate(ds):
            text = row.get("text", "")
            # Format: "<HUMAN>: ...\n<ASSISTANT>: ..."
            m = re.search(r"<HUMAN>:\s*(.+?)\s*<ASSISTANT>:\s*(.+)", text, re.DOTALL)
            if not m:
                continue
            q = clean_text(m.group(1))
            r = clean_text(m.group(2))
            if len(q) > 20 and len(r) > 50:
                records.append({
                    "id": f"hf_helio_{i}",
                    "question": q,
                    "response": r,
                    "topic": detect_topic(q),
                    "source": "hf_helio",
                })
        print(f"    → {len(records)} usable records from heliosbrahma")
        return records
    except Exception as e:
        print(f"    ⚠ Could not load heliosbrahma: {e}")
        return []


def download_all_hf() -> List[Dict]:
    records = []
    records += download_helio()
    return records


# ────────────────────────────────────────────────────────────────────────────
# Step 3 — deduplicate and write conversations.jsonl
# ────────────────────────────────────────────────────────────────────────────

def deduplicate(records: List[Dict]) -> List[Dict]:
    seen = set()
    out = []
    for r in records:
        key = hashlib.md5(r["question"].lower().encode()).hexdigest()
        if key not in seen:
            seen.add(key)
            out.append(r)
    return out


def write_processed(records: List[Dict], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"  Written {len(records)} records → {path}")


# ────────────────────────────────────────────────────────────────────────────
# Step 4 — rebuild ChromaDB (wipe and rebuild from fresh corpus)
# ────────────────────────────────────────────────────────────────────────────

def rebuild_chroma() -> int:
    """Delete stale chroma_db dir and trigger a fresh build via LocalHybridIndex."""
    import shutil
    chroma_path = _BRAIN_DIR / "rag" / "chroma_db"
    if chroma_path.exists():
        shutil.rmtree(chroma_path)
        print(f"  Removed stale ChromaDB at {chroma_path}")

    # Import triggers _build_corpus() + ChromaDB ingest on first call
    from rag.local_index import get_local_index, _build_corpus
    corpus = _build_corpus()
    print(f"  Corpus built: {len(corpus)} documents (conversations + knowledge + PDFs)")

    idx = get_local_index()
    idx._ensure_ready()
    chroma_count = idx._chroma.count() if idx._chroma else 0
    print(f"  ChromaDB: {chroma_count} vectors indexed")
    return chroma_count


# ────────────────────────────────────────────────────────────────────────────
# Step 5 — upsert to Pinecone
# ────────────────────────────────────────────────────────────────────────────

def upsert_to_pinecone(records: List[Dict], batch_size: int = 100) -> int:
    from rag.config import get_or_create_index
    from rag.embeddings import get_embedding_model

    index = get_or_create_index()
    if index is None:
        print("  ⚠ Pinecone unavailable — skipping Pinecone upsert")
        return 0

    existing_stats = index.describe_index_stats()
    existing_count = existing_stats.total_vector_count
    print(f"  Pinecone currently has {existing_count} vectors")

    model = get_embedding_model()
    total = 0

    for i in range(0, len(records), batch_size):
        batch = records[i : i + batch_size]
        texts = [r["question"] for r in batch]
        embeddings = model.embed_documents(texts)
        vectors = [
            {
                "id": r["id"],
                "values": emb,
                "metadata": {
                    "question": r["question"][:1000],
                    "response": r["response"][:1000],
                    "topic": r["topic"],
                    "source": r["source"],
                },
            }
            for r, emb in zip(batch, embeddings)
        ]
        index.upsert(vectors=vectors)
        total += len(vectors)
        print(f"    Upserted {total}/{len(records)} …", end="\r")

    print()
    final_stats = index.describe_index_stats()
    print(f"  Pinecone now has {final_stats.total_vector_count} vectors")
    return total


# ────────────────────────────────────────────────────────────────────────────
# Main
# ────────────────────────────────────────────────────────────────────────────

def main():
    print("=" * 65)
    print("RAG Data Expansion + Full Index Rebuild")
    print("=" * 65)

    # 1. Load existing HF data (full 3,512 records, not just the 840 processed before)
    print("\n[1/5] Loading existing raw HF data …")
    base_records = load_existing_hf()

    # 2. Download additional HF datasets
    print("\n[2/5] Downloading additional HuggingFace datasets …")
    extra_records = download_all_hf()

    # 3. Merge + deduplicate
    print("\n[3/5] Merging and deduplicating …")
    all_records = deduplicate(base_records + extra_records)
    print(f"  Total unique records: {len(all_records)}")

    # Topic breakdown
    from collections import Counter
    topics = Counter(r["topic"] for r in all_records)
    for t, c in topics.most_common(10):
        print(f"    {t:20s} {c}")

    # Write to conversations.jsonl
    conv_path = _PROCESSED_DIR / "conversations.jsonl"
    write_processed(all_records, conv_path)

    # 4. Rebuild ChromaDB
    print("\n[4/5] Rebuilding local ChromaDB hybrid index …")
    chroma_count = rebuild_chroma()

    # 5. Upsert new records to Pinecone
    print("\n[5/5] Upserting to Pinecone …")
    upserted = upsert_to_pinecone(all_records)

    print("\n" + "=" * 65)
    print("✓ Done.")
    print(f"  conversations.jsonl : {len(all_records)} records")
    print(f"  ChromaDB            : {chroma_count} vectors")
    print(f"  Pinecone upserted   : {upserted} records")
    print("=" * 65)


if __name__ == "__main__":
    main()
