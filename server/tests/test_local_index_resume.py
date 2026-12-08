"""An interrupted first build of the local Chroma index is finished on the next boot,
instead of the partial index being reused forever."""
import pytest

pytest.importorskip("chromadb")
from rag import local_index as li  # noqa: E402


def test_partial_index_is_completed_on_next_boot(tmp_path, monkeypatch):
    monkeypatch.setattr(li, "_CHROMA_PATH", tmp_path / "chroma")
    corpus = [li.RawDoc(doc_id=f"d{i}", text=f"coping with stress, note {i}") for i in range(5)]

    first = li.LocalHybridIndex()
    first._init_chroma(corpus[:2])          # a first boot killed after two documents
    assert first._chroma.count() == 2

    second = li.LocalHybridIndex()
    second._init_chroma(corpus)             # next boot: only the missing three are added
    assert second._chroma.count() == 5

    third = li.LocalHybridIndex()
    third._init_chroma(corpus)              # complete index: nothing re-added
    assert third._chroma.count() == 5
