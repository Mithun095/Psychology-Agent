"""Voice call signaling relay + counsellor care notes that Aria reads."""
import asyncio

import pytest
from fastapi import HTTPException

from app.services import calls
from app.services import chat as chat_svc
from app.services import escalation as esc_svc
from app.utils.websocket import manager

pytestmark = pytest.mark.anyio

MEMBER = {"id": "m1", "role": "user", "username": "member1"}
PRO = {"id": "p1", "role": "professional", "username": "dr_pro", "is_verified": True}
OTHER_PRO = {"id": "p2", "role": "professional", "username": "dr_other", "is_verified": True}


@pytest.fixture(autouse=True)
def _no_kick(monkeypatch):
    monkeypatch.setattr(esc_svc, "_kick_ladder", lambda _id: None)


@pytest.fixture
def sent(monkeypatch):
    out = []

    async def _send(msg, uid):
        out.append((uid, msg))
    monkeypatch.setattr(manager, "send_personal_message", _send)
    return out


async def _claimed_session():
    sid = (await chat_svc.create_session(MEMBER["id"])).session_id
    item, _ = await esc_svc.create_escalation(sid, MEMBER["id"], priority="high")
    await esc_svc.claim_escalation(item["id"], PRO["id"])
    return sid, item


async def test_signals_relay_both_ways(db, sent):
    sid, _ = await _claimed_session()
    await calls.relay_signal(MEMBER, sid, "ring", None)
    await calls.relay_signal(PRO, sid, "offer", {"type": "offer", "sdp": "v=0"})
    (to1, m1), (to2, m2) = sent
    assert to1 == "p1" and m1["type"] == "call_signal" and m1["kind"] == "ring" and m1["from"] == "member"
    assert to2 == "m1" and m2["from"] == "counsellor" and m2["data"]["sdp"] == "v=0" and m2["session_id"] == sid


async def test_only_the_two_parties_of_a_claimed_session_can_signal(db, sent):
    sid, _ = await _claimed_session()
    with pytest.raises(HTTPException) as e:
        await calls.relay_signal(OTHER_PRO, sid, "ring", None)
    assert e.value.status_code == 403
    loose = (await chat_svc.create_session("m9")).session_id  # nobody has joined
    with pytest.raises(HTTPException) as e:
        await calls.relay_signal({"id": "m9", "role": "user"}, loose, "ring", None)
    assert e.value.status_code == 409
    with pytest.raises(HTTPException) as e:
        await calls.relay_signal(MEMBER, "session_nope", "ring", None)
    assert e.value.status_code == 404
    assert sent == []


async def test_hand_back_ends_signaling(db, sent):
    sid, item = await _claimed_session()
    await esc_svc.close_escalation(item["id"], PRO["id"])
    with pytest.raises(HTTPException) as e:
        await calls.relay_signal(PRO, sid, "hangup", None)
    assert e.value.status_code == 409


async def test_accept_is_audit_logged(db, sent):
    sid, _ = await _claimed_session()
    await calls.relay_signal(MEMBER, sid, "accept", None)
    log = await db["access_logs"].find_one({"resource": "voice_call"})
    assert log and log["accessor_id"] == "p1" and log["owner_user_id"] == "m1" and log["session_id"] == sid


def test_signal_payload_is_bounded():
    from pydantic import ValidationError
    from app.api.v1.calls import SignalRequest
    SignalRequest(kind="ice", data={"candidate": "x" * 100})
    for bad in ({"kind": "explode"}, {"kind": "offer", "data": {"sdp": "x" * 25_000}}):
        with pytest.raises(ValidationError):
            SignalRequest(**bad)


async def test_care_note_saved_and_read_back_for_aria(db, sent):
    sid, item = await _claimed_session()
    await calls.save_care_note(PRO, sid, "Call: she agreed to text her sister Riya tonight.")
    await esc_svc.close_escalation(item["id"], PRO["id"])  # still allowed after hand-back
    await calls.save_care_note(PRO, sid, "Follow-up booked for Friday.")
    with pytest.raises(HTTPException) as e:
        await calls.save_care_note(OTHER_PRO, sid, "not mine")
    assert e.value.status_code == 403
    ctx = await calls.care_notes_context("m1")
    assert "Friday" in ctx and "Riya" in ctx and ctx.index("Friday") < ctx.index("Riya")  # newest first
    assert await calls.care_notes_context("someone-else") == ""


async def test_care_notes_listed_for_the_counsellor_who_took_the_chat(db, sent):
    sid, item = await _claimed_session()
    await calls.save_care_note(PRO, sid, "Safe tonight.")
    await esc_svc.close_escalation(item["id"], PRO["id"])
    await calls.save_care_note(PRO, sid, "Follow-up Friday.")
    notes = await calls.list_care_notes(PRO, sid)
    assert [n["text"] for n in notes] == ["Follow-up Friday.", "Safe tonight."] and "_id" not in notes[0]
    with pytest.raises(HTTPException) as e:
        await calls.list_care_notes(OTHER_PRO, sid)
    assert e.value.status_code == 403


async def test_closed_history_is_only_my_hand_backs_latest_first(db, sent):
    sid1, first = await _claimed_session()
    sid2, second = await _claimed_session()
    theirs = (await chat_svc.create_session("m2")).session_id
    other, _ = await esc_svc.create_escalation(theirs, "m2", priority="high")
    await esc_svc.claim_escalation(other["id"], OTHER_PRO["id"])
    for esc_id, pro in ((first["id"], PRO), (second["id"], PRO), (other["id"], OTHER_PRO)):
        await esc_svc.close_escalation(esc_id, pro["id"])
    mine = await esc_svc.list_escalations("closed", PRO["id"])
    assert [e["session_id"] for e in mine] == [sid2, sid1]
    assert all(e["status"] == "closed" for e in mine)
    # The live queue no longer carries them.
    assert await esc_svc.list_escalations() == []


def test_composer_gets_care_notes_as_their_own_block(monkeypatch):
    from core import responder
    from core.analysis import Analysis, SafetyAssessment, MessageSignals
    from langchain_core.messages import HumanMessage
    seen = {}

    class _Cap:
        async def ainvoke(self, msgs, **k):
            seen["system"] = "\n".join(str(m.content) for m in msgs)
            return type("R", (), {"content": "ok"})()

    monkeypatch.setattr(responder, "get_llm", lambda: _Cap())
    asyncio.run(responder.compose(Analysis(safety=SafetyAssessment(), signals=MessageSignals()),
                                  [HumanMessage(content="hey, I'm back")], 5,
                                  care_notes="Counsellor call: agreed to text sister Riya tonight.", prefetch={}))
    assert "Care team notes" in seen["system"] and "Riya" in seen["system"]
    assert "Earlier in this conversation" not in seen["system"]
