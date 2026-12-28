"""The words behind a flag reach only the clinician who claimed the chat."""
import pytest
from fastapi import HTTPException

from app.api.v1 import chat as chat_api
from app.services import consent as consent_svc, escalation as esc_svc, professionals as prof_svc

pytestmark = pytest.mark.anyio
SIGN = {"sign": "passive_wish", "quote": "wish I would not wake up", "message": 2, "when": "current"}


@pytest.fixture
def sent(monkeypatch):
    out = []

    async def _notify(msg):
        out.append(msg)
    monkeypatch.setattr(chat_api.manager, "notify_professionals", _notify)
    monkeypatch.setattr(chat_api, "spawn", lambda coro, *a: coro.close())
    monkeypatch.setattr(esc_svc, "_kick_ladder", lambda *_: None)
    return out


async def _flag(db, **result):
    await db["sessions"].insert_one({"session_id": "s1", "user_id": "u1"})
    await chat_api._apply_safety("s1", "u1", {"evidence": [SIGN], "triage_action": "suggest_professional", **result}, 0)


async def test_quiet_flag_and_quotes_only_for_the_claimer(db, sent):
    p1, p2 = [str((await db["users"].insert_one({"username": n, "role": "professional", "is_verified": True})).inserted_id)
              for n in ("p1", "p2")]
    await _flag(db)
    item = (await esc_svc.list_escalations())[0]
    assert item["priority"] == "low" and item["next_alert_at"] is None      # nobody is paged
    assert SIGN["quote"] not in str(item) + str(sent)                       # not in the shared queue
    with pytest.raises(HTTPException) as e:
        await prof_svc.view_transcript({"id": p2}, "s1")
    assert e.value.status_code == 403
    await consent_svc.grant_consent("u1", p2, ["transcript"])
    assert (await prof_svc.view_transcript({"id": p2}, "s1"))["evidence"] == []   # consent alone: no
    await db["escalations"].update_one({"session_id": "s1"}, {"$set": {"status": "claimed", "claimed_by": p1}})
    got = (await prof_svc.view_transcript({"id": p1}, "s1"))["evidence"]
    assert [(s["sign"], s["quote"]) for s in got] == [(SIGN["sign"], SIGN["quote"])]
    assert await db["access_logs"].count_documents({"accessor_id": p1, "session_id": "s1"}) == 1


async def test_repeats_merge_and_past_or_absent_signs_do_not_flag(db, sent):
    await _flag(db)
    await esc_svc.save_evidence("s1", "u1", [SIGN, {**SIGN, "sign": "method", "quote": "thought about how"}])
    assert len(await esc_svc.get_evidence("s1")) == 2
    await db["escalations"].delete_many({})
    await chat_api._apply_safety("s2", "u1", {"evidence": [{**SIGN, "when": "past"}], "triage_action": "suggest_professional"}, 0)
    await chat_api._apply_safety("s2", "u1", {"evidence": [], "triage_action": "suggest_professional"}, 0)
    assert await db["escalations"].count_documents({}) == 0 and not await esc_svc.get_evidence("s2")


async def test_evidence_is_deleted_with_the_chat(db, sent):
    from app.services.chat import delete_session
    await _flag(db)
    await db["escalations"].update_many({}, {"$set": {"status": "closed"}})
    await delete_session("s1", "u1")
    assert await db["risk_evidence"].count_documents({}) == 0
