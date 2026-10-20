"""
Move per-user memory vectors out of Pinecone's default (RAG corpus) namespace into
the dedicated "memories" namespace. Idempotent: copy -> verify -> delete, so a rerun
only picks up what is still left in the default namespace.

Finds memories by id prefix "mem_" and by metadata type == "memory" (the latter via
a filtered query, capped at 1000 per run — rerun until it reports 0).

Usage:
    cd server/brain && python -m data.scripts.migrate_memories_namespace --dry-run
    cd server/brain && python -m data.scripts.migrate_memories_namespace
"""

import argparse
import os
import sys

_BRAIN_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _BRAIN_DIR not in sys.path:
    sys.path.insert(0, _BRAIN_DIR)

from rag.config import get_or_create_index, rag_settings, MEMORY_NAMESPACE  # noqa: E402
from core.memory import list_ids  # noqa: E402

_BATCH = 100


def _find_memory_ids(index) -> list:
    ids = set(list_ids(index, "mem_", ""))
    dim = rag_settings.embedding_dimension
    res = index.query(vector=[dim ** -0.5] * dim, top_k=1000, namespace="",
                      filter={"type": {"$eq": "memory"}}, include_metadata=False)
    ids.update(m.id for m in res.matches)
    return sorted(ids)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="only report what would move")
    args = ap.parse_args()

    index = get_or_create_index()
    if index is None:
        print("No Pinecone index available — nothing to migrate.")
        return 1

    ids = _find_memory_ids(index)
    print(f"Found {len(ids)} memory vector(s) in the default namespace.")
    if args.dry_run or not ids:
        if ids:
            print("Sample:", ids[:5])
        print("Dry run — nothing changed." if args.dry_run else "Nothing to do.")
        return 0

    moved = 0
    for i in range(0, len(ids), _BATCH):
        batch = ids[i:i + _BATCH]
        vectors = index.fetch(ids=batch, namespace="").vectors
        index.upsert(vectors=[{"id": vid, "values": list(v.values), "metadata": dict(v.metadata or {})}
                              for vid, v in vectors.items()], namespace=MEMORY_NAMESPACE)
        # Only delete what is confirmed present in the memories namespace.
        copied = set(index.fetch(ids=list(vectors), namespace=MEMORY_NAMESPACE).vectors)
        if copied:
            index.delete(ids=sorted(copied), namespace="")
        moved += len(copied)
        if len(copied) < len(vectors):
            print(f"⚠ {len(vectors) - len(copied)} vector(s) not yet visible in '{MEMORY_NAMESPACE}'; "
                  "left in place — rerun to finish.")
    print(f"Moved {moved} vector(s) to '{MEMORY_NAMESPACE}'.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
