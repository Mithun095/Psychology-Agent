import asyncio
from datetime import datetime, timedelta

import pytest
from bson import ObjectId

from app.services import escalation as esc_svc
from app.services import handoff

pytestmark = pytest.mark.anyio


@pytest.fixture
def sent(monkeypatch):
    log = {"alerts": [], "member": [], "member_push": []}

    async def fake_alert(esc, rids, step):
        log["alerts"].append((step, sorted(rids)))
        return [{"at": datetime.utcnow(), "step": step, "channel": "dashboard", "recipient_id": r,
                 "ok": True, "error": ""} for r in rids]

    async def fake_member(message, user_id):
        if message.get("type") == "handoff_status":
            log["member"].append(message["state"])

    async def fake_member_push(user_id, title, body):
        log["member_push"].append(user_id)

    monkeypatch.setattr(handoff, "send_alert", fake_alert)
    monkeypatch.setattr(handoff, "send_member_push", fake_member_push)
    monkeypatch.setattr(handoff.manager, "send_personal_message", fake_member)
    monkeypatch.setattr(esc_svc, "_kick_ladder", lambda _id: None)  # tests drive the ladder
    return log


async def _users(db, pros=1, admins=0):
    ids = []
    for i in range(pros):
        ids.append(str((await db["users"].insert_one(
            {"username": f"p{i}", "role": "professional", "is_verified": True,
             "availability": "available"})).inserted_id))
    for i in range(admins):
        ids.append(str((await db["users"].insert_one({"username": f"a{i}", "role": "admin"})).inserted_id))
    return ids


async def _high(db):
    item, _ = await esc_svc.create_escalation("s1", "m1", priority="high")
    doc = await db["escalations"].find_one({"_id": ObjectId(item["id"])})
    return item["id"], doc["ladder_started_at"]


async def test_concurrent_advance_alerts_once(db, sent):
    await _users(db, pros=1)
    eid, t0 = await _high(db)
    results = await asyncio.gather(handoff.advance(eid, t0), handoff.advance(eid, t0))
    assert sorted(results) == [False, True] and len(sent["alerts"]) == 1
    assert sent["member"] == ["alerted"]
    doc = await db["escalations"].find_one({"_id": ObjectId(eid)})
    assert doc["ladder_step"] == 1 and len(doc["alerts"]) == 1


async def test_restart_safe_next_step_fires_once(db, sent):
    await _users(db, pros=1, admins=1)
    eid, t0 = await _high(db)
    await handoff.advance(eid, t0)
    assert await handoff.sweep(t0 + timedelta(seconds=61)) == 1
    assert await handoff.sweep(t0 + timedelta(seconds=62)) == 0
    assert [s for s, _ in sent["alerts"]] == [1, 2] and len(sent["alerts"][1][1]) == 2  # pro + admin


async def test_no_one_on_call_member_gets_fallback_and_admins_alerted(db, sent):
    admin = (await _users(db, pros=0, admins=1))[0]
    eid, t0 = await _high(db)
    assert await handoff.advance(eid, t0)
    assert sent["alerts"] == [(2, [admin])]
    assert "fallback" in sent["member"] and sent["member_push"] == ["m1"]
    assert (await db["escalations"].find_one({"_id": ObjectId(eid)}))["fallback_shown_at"] is not None


async def test_expire_sets_status_and_stops(db, sent):
    await _users(db, pros=1)
    eid, t0 = await _high(db)
    await handoff.advance(eid, t0)
    await db["escalations"].update_one({"_id": ObjectId(eid)}, {"$set": {"next_alert_at": t0}})
    await handoff.advance(eid, t0 + timedelta(seconds=1801))
    doc = await db["escalations"].find_one({"_id": ObjectId(eid)})
    assert doc["status"] == "expired" and doc["next_alert_at"] is None
    assert len(sent["alerts"]) == 1  # no alert on expiry
    assert await handoff.sweep(t0 + timedelta(seconds=4000)) == 0


async def test_ack_stops_ladder_then_resumes_if_not_claimed(db, sent):
    pro = (await _users(db, pros=1))[0]
    eid, t0 = await _high(db)
    await handoff.advance(eid, t0)
    acked = await esc_svc.ack_escalation(eid, pro)
    assert "acknowledged" in sent["member"]
    acked_at = (await db["escalations"].find_one({"_id": ObjectId(eid)}))["acked_at"]
    assert await handoff.sweep(acked_at + timedelta(seconds=100)) == 0
    assert await handoff.sweep(acked_at + timedelta(seconds=181)) == 1
    assert sent["alerts"][-1][0] == 2
