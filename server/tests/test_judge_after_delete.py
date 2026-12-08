"""A CTRS / safety-judge row written after its chat was deleted (the judge runs for
seconds after a disconnect) is removed, so account deletion leaves nothing behind."""
import sys
import types

import pytest

from app.api.v1 import chat as chat_api
from app.services import chat as chat_svc


@pytest.mark.anyio
async def test_scores_for_a_deleted_chat_are_removed(db, monkeypatch):
    async def slow_judge(session_id, user_id, turn_count):
        # The account/chat is deleted while the judge is busy, then the judge saves.
        await db.sessions.delete_many({"session_id": session_id})
        await db.ctrs_scores.insert_one({"session_id": session_id, "user_id": user_id, "total": 3})

    monkeypatch.setitem(sys.modules, "eval.ctrs", types.SimpleNamespace(score_session=slow_judge))
    sid = (await chat_svc.create_session("m1")).session_id
    await chat_api._audit_and_score(sid, "m1", "[session end]", "", run_ctrs=True, turn_count=5)
    assert await db.ctrs_scores.count_documents({"session_id": sid}) == 0


@pytest.mark.anyio
async def test_scores_for_a_live_chat_are_kept(db, monkeypatch):
    async def judge(session_id, user_id, turn_count):
        await db.ctrs_scores.insert_one({"session_id": session_id, "user_id": user_id, "total": 40})

    monkeypatch.setitem(sys.modules, "eval.ctrs", types.SimpleNamespace(score_session=judge))
    sid = (await chat_svc.create_session("m1")).session_id
    await chat_api._audit_and_score(sid, "m1", "[session end]", "", run_ctrs=True, turn_count=5)
    assert await db.ctrs_scores.count_documents({"session_id": sid}) == 1
