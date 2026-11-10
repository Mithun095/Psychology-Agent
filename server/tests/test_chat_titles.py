"""Chat titles (auto after 3rd/8th message, never after a rename), rename, delete."""
import pytest

from app.services import chat as chat_svc
import app.services.brain as brain_svc

pytestmark = pytest.mark.anyio


async def _chat(user="u-t", n_user=0):
    s = await chat_svc.create_session(user)
    for i in range(n_user):
        await chat_svc.save_message(s.session_id, "user", f"message {i} about exams and sleep")
        await chat_svc.save_message(s.session_id, "agent", "reply")
    return s.session_id


async def test_auto_title_after_third_and_eighth_message(db, monkeypatch):
    calls = []

    async def fake_title(msgs):
        calls.append(len(msgs))
        return f"Exam stress #{len(calls)}"
    monkeypatch.setattr(brain_svc, "make_chat_title", fake_title)
    sid = await _chat(n_user=2)
    await chat_svc.maybe_retitle(sid)
    assert calls == []  # still the first-message title
    await chat_svc.save_message(sid, "user", "third")
    await chat_svc.maybe_retitle(sid)
    await chat_svc.maybe_retitle(sid)  # same count: not again
    doc = await db["sessions"].find_one({"session_id": sid})
    assert calls == [1 * 5] and doc["title"] == "Exam stress #1"
    for i in range(5):
        await chat_svc.save_message(sid, "user", f"more {i}")
    await chat_svc.maybe_retitle(sid)
    assert len(calls) == 2


async def test_manual_rename_is_never_replaced(db, monkeypatch):
    async def fake_title(msgs):
        return "Auto title"
    monkeypatch.setattr(brain_svc, "make_chat_title", fake_title)
    sid = await _chat(n_user=2)
    await chat_svc.rename_session(sid, "u-t", "  My   exam week  ")
    await chat_svc.save_message(sid, "user", "third")
    await chat_svc.maybe_retitle(sid)
    doc = await db["sessions"].find_one({"session_id": sid})
    assert doc["title"] == "My exam week" and doc["title_custom"] is True


async def test_rename_rules(db):
    sid = await _chat()
    with pytest.raises(ValueError):
        await chat_svc.rename_session(sid, "u-t", "   ")
    with pytest.raises(ValueError):
        await chat_svc.rename_session(sid, "u-t", "x" * 81)
    with pytest.raises(LookupError):
        await chat_svc.rename_session(sid, "someone-else", "Mine now")


async def test_delete_removes_chat_and_messages(db):
    sid = await _chat(n_user=2)
    await db["escalations"].insert_one({"session_id": sid, "user_id": "u-t", "status": "closed"})
    with pytest.raises(LookupError):
        await chat_svc.delete_session(sid, "someone-else")
    out = await chat_svc.delete_session(sid, "u-t")
    assert out["deleted"] and out["messages"] == 4 and out["escalations"] == 1
    assert await db["sessions"].find_one({"session_id": sid}) is None
    assert await db["messages"].count_documents({"session_id": sid}) == 0


async def test_delete_blocked_while_a_counsellor_is_involved(db):
    sid = await _chat(n_user=1)
    await db["escalations"].insert_one({"session_id": sid, "user_id": "u-t", "status": "claimed"})
    with pytest.raises(PermissionError):
        await chat_svc.delete_session(sid, "u-t")
    assert await db["messages"].count_documents({"session_id": sid}) == 2
    sid2 = await _chat(n_user=1)
    await db["sessions"].update_one({"session_id": sid2}, {"$set": {"human_controlled": True}})
    with pytest.raises(PermissionError):
        await chat_svc.delete_session(sid2, "u-t")
