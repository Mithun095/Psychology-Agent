"""A member must never sit unheard: an abandoned claim, a lapsed alert, a slow alert channel
or a failed database write may not cut them off from a person or from the helplines."""
import asyncio
from datetime import datetime, timedelta

import pytest
from bson import ObjectId
from fastapi import HTTPException

from app.api.v1 import chat as chat_api
from app.services import escalation as esc_svc
from app.services import handoff
from app.services.chat import create_session, get_session

pytestmark = pytest.mark.anyio

DANGER = "I am going to kill myself tonight, I have the pills ready"


@pytest.fixture
def quiet(monkeypatch):
    """No real alerts; record what the member is sent."""
    log = {"alerts": [], "member": []}

    async def fake_alert(esc, rids, step):
        log["alerts"].append(sorted(rids))
        return []

    async def fake_send(message, user_id):
        log["member"].append((user_id, message.get("type"), message.get("human_controlled")))

    monkeypatch.setattr(handoff, "send_alert", fake_alert)
    monkeypatch.setattr(esc_svc.manager, "send_personal_message", fake_send)
    monkeypatch.setattr(esc_svc, "_kick_ladder", lambda _id: None)
    monkeypatch.setattr(esc_svc.manager, "active_connections", {})
    return log


async def _claimed(db, priority="high"):
    pro = str((await db["users"].insert_one({"username": "p", "role": "professional", "is_verified": True})).inserted_id)
    session = await create_session("m1")
    item, _ = await esc_svc.create_escalation(session.session_id, "m1", priority=priority)
    await esc_svc.claim_escalation(item["id"], pro)
    return session.session_id, item["id"], pro


async def test_waiting_member_is_handed_back_when_the_counsellor_is_gone(db, quiet):
    sid, eid, pro = await _claimed(db)
    assert await esc_svc.note_member_waiting(sid) is True
    assert await esc_svc.note_member_waiting(sid) is False       # only the first message starts the clock
    assert await esc_svc.reopen_abandoned() == 0                 # not yet: the wait is still short
    later = datetime.utcnow() + timedelta(seconds=91)
    assert await esc_svc.reopen_abandoned(later) == 1
    doc = await db["escalations"].find_one({"_id": ObjectId(eid)})
    assert doc["status"] == "open" and doc["claimed_by"] is None and doc["next_alert_at"] is not None
    assert not (await get_session(sid)).get("human_controlled")  # Aria answers again
    assert ("m1", "control", False) in quiet["member"]


async def test_connected_or_replying_counsellor_keeps_the_chat(db, quiet, monkeypatch):
    sid, eid, pro = await _claimed(db)
    await esc_svc.note_member_waiting(sid)
    later = datetime.utcnow() + timedelta(seconds=600)
    monkeypatch.setattr(esc_svc.manager, "active_connections", {pro: [object()]})
    assert await esc_svc.reopen_abandoned(later) == 0            # connected (maybe on a call): left alone
    monkeypatch.setattr(esc_svc.manager, "active_connections", {})
    await esc_svc.clear_member_waiting(sid)                      # they replied
    assert await esc_svc.reopen_abandoned(later) == 0
    assert (await db["escalations"].find_one({"_id": ObjectId(eid)}))["status"] == "claimed"


async def test_danger_while_the_counsellor_is_offline_reopens_at_once(db, quiet, monkeypatch):
    sid, eid, pro = await _claimed(db)
    spawned = []
    monkeypatch.setattr(chat_api, "spawn", lambda coro, *_: (spawned.append(coro), coro.close()))
    session = await get_session(sid)
    assert await chat_api._relay_to_counsellor(sid, "m1", session, "ok, thank you") is True
    assert len(spawned) == 1                                     # the counsellor is alerted elsewhere
    assert (await db["escalations"].find_one({"_id": ObjectId(eid)}))["status"] == "claimed"
    assert await chat_api._relay_to_counsellor(sid, "m1", session, DANGER) is False
    assert (await db["escalations"].find_one({"_id": ObjectId(eid)}))["status"] == "open"
    assert not (await get_session(sid)).get("human_controlled")


async def test_an_unanswered_alert_does_not_count_as_reaching_a_human(db, quiet):
    session = await create_session("m1")
    sid = session.session_id
    item, _ = await esc_svc.create_escalation(sid, "m1", priority="high")
    flagged = {"escalated_to_professional": True}
    assert await chat_api._handed_off(sid, flagged) is True      # the alert is live
    await db["escalations"].update_one({"_id": ObjectId(item["id"])}, {"$set": {"status": "expired"}})
    assert await chat_api._handed_off(sid, flagged) is False     # nobody came: the next message may alert again
    assert await chat_api._handed_off(sid, {}) is False
    # ...and a counsellor who turns up late can still take it.
    pro = str((await db["users"].insert_one({"username": "late", "role": "professional"})).inserted_id)
    assert (await esc_svc.claim_escalation(item["id"], pro))["status"] == "claimed"
    assert await chat_api._handed_off(sid, flagged) is True


async def test_late_claim_is_refused_when_a_newer_alert_exists(db, quiet):
    session = await create_session("m1")
    old, _ = await esc_svc.create_escalation(session.session_id, "m1", priority="high")
    await db["escalations"].update_one({"_id": ObjectId(old["id"])}, {"$set": {"status": "expired"}})
    await esc_svc.create_escalation(session.session_id, "m1", priority="high")
    with pytest.raises(HTTPException) as e:
        await esc_svc.claim_escalation(old["id"], "someone")
    assert e.value.status_code == 409 and "newer alert" in e.value.detail


async def test_a_failed_write_never_skips_the_alert(db, quiet, monkeypatch):
    session = await create_session("m1")

    async def boom(*_a, **_k):
        raise RuntimeError("database write failed")

    for name in ("mark_crisis_detected", "record_risk_mention", "mark_escalated", "save_evidence"):
        monkeypatch.setattr(chat_api, name, boom)
    monkeypatch.setattr(chat_api, "spawn", lambda coro, *_: coro.close())
    result = {"crisis_level": "critical", "risk_stage": "escalate", "should_escalate": True, "evidence": []}
    await chat_api._apply_safety(session.session_id, "m1", result, 0)   # must not raise
    doc = await db["escalations"].find_one({"session_id": session.session_id})
    assert doc and doc["priority"] == "high" and doc["status"] == "open"


async def test_one_stuck_alert_does_not_stop_the_sweeper(db, quiet, monkeypatch):
    for sid in ("a", "b"):
        await esc_svc.create_escalation(sid, "m", priority="high")
    real, release = handoff.advance, asyncio.Event()
    stuck_id = str((await db["escalations"].find_one({"session_id": "a"}))["_id"])

    async def advance(esc_id, now=None):
        if esc_id == stuck_id:
            await release.wait()                                  # a push service that never answers
        return await real(esc_id, now)

    monkeypatch.setattr(handoff, "advance", advance)
    monkeypatch.setattr(handoff, "SWEEP_WAIT_S", 0.5)
    assert await asyncio.wait_for(handoff.sweep(), 5) == 1        # the other alert still fired
    release.set()
    await asyncio.gather(*handoff._SLOW)


def test_trouble_message_carries_helplines_only_when_the_words_carry_risk():
    assert "14416" not in chat_api._trouble_message("what is a good book on sleep?")
    risky = chat_api._trouble_message(DANGER)
    assert "trouble responding" in risky and ("14416" in risky or "tel:" in risky)


async def test_member_gets_helplines_while_an_alert_channel_is_slow(db, quiet, monkeypatch):
    item, _ = await esc_svc.create_escalation("s1", "m1", priority="high")   # nobody on call: fallback at once
    release, states = asyncio.Event(), []

    async def slow_alert(esc, rids, step):
        await release.wait()
        return []

    async def member(message, user_id):
        if message.get("type") == "handoff_status":
            states.append(message["state"])

    monkeypatch.setattr(handoff, "send_alert", slow_alert)
    monkeypatch.setattr(handoff.manager, "send_personal_message", member)
    monkeypatch.setattr(handoff, "MEMBER_GRACE_S", 0.2)
    started = (await db["escalations"].find_one({"_id": ObjectId(item["id"])}))["ladder_started_at"]
    task = asyncio.ensure_future(handoff.advance(item["id"], started))
    await asyncio.sleep(1)
    assert "fallback" in states and not task.done()               # told before the alert finished
    release.set()
    assert await task is True
