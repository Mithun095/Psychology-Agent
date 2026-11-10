"""Regression tests for the final-review findings (C1-C3, I1-I3, I5)."""
import asyncio
import time
from datetime import datetime, timedelta

import pytest
from bson import ObjectId

from app.services import alerts
from app.services import escalation as esc_svc
from app.services import handoff
from app.services import professionals as prof

pytestmark = pytest.mark.anyio


@pytest.fixture
def sent(monkeypatch):
    log = {"alerts": [], "member": [], "member_push": []}

    async def fake_alert(esc, rids, step):
        log["alerts"].append((step, esc.get("acked_at")))
        return []

    async def fake_member(message, user_id):
        if message.get("type") == "handoff_status":
            log["member"].append(message["state"])

    async def fake_member_push(user_id, title, body):
        log["member_push"].append(user_id)

    monkeypatch.setattr(handoff, "send_alert", fake_alert)
    monkeypatch.setattr(handoff, "send_member_push", fake_member_push)
    monkeypatch.setattr(handoff.manager, "send_personal_message", fake_member)
    monkeypatch.setattr(esc_svc, "_kick_ladder", lambda _id: None)
    return log


async def _pro(db, availability="available"):
    doc = {"username": f"p{ObjectId()}", "role": "professional", "is_verified": True}
    if availability:
        doc["availability"] = availability
    return str((await db["users"].insert_one(doc)).inserted_id)


async def _doc(db, eid):
    return await db["escalations"].find_one({"_id": ObjectId(eid)})


async def test_acked_low_upgraded_to_high_starts_fresh(db, sent):  # C1
    pro = await _pro(db)
    low, _ = await esc_svc.create_escalation("s1", "m1", priority="low")
    await esc_svc.ack_escalation(low["id"], pro)
    high, changed = await esc_svc.create_escalation("s1", "m1", priority="high")
    d = await _doc(db, high["id"])
    assert changed and d["acked_at"] is None and d["acked_by"] is None and d["fallback_shown_at"] is None
    assert await handoff.advance(high["id"], d["ladder_started_at"])
    assert sent["alerts"][-1] == (1, None) and sent["member"] == ["alerted"]
    again = await esc_svc.ack_escalation(high["id"], pro)
    assert again["acked_by"] == pro


async def test_low_items_are_never_due(db, sent):  # C2
    for i in range(3):
        await esc_svc.create_escalation(f"s{i}", "m1", priority="low")
    assert await db["escalations"].count_documents({"next_alert_at": {"$ne": None}}) == 0
    assert await handoff.sweep(datetime.utcnow() + timedelta(days=3)) == 0


async def test_due_item_with_nothing_to_do_is_cleared(db, sent):  # C2 (acked medium)
    pro = await _pro(db)
    med, _ = await esc_svc.create_escalation("s1", "m1", priority="medium")
    await handoff.advance(med["id"], (await _doc(db, med["id"]))["ladder_started_at"])
    await esc_svc.ack_escalation(med["id"], pro)
    later = datetime.utcnow() + timedelta(hours=1)
    await handoff.sweep(later)
    assert (await _doc(db, med["id"]))["next_alert_at"] is None


async def test_released_old_claim_restarts_ladder_instead_of_expiring(db, sent):  # C3
    pro = await _pro(db)
    item, _ = await esc_svc.create_escalation("s1", "m1", priority="high")
    old = datetime.utcnow() - timedelta(hours=2)
    await db["escalations"].update_one({"_id": ObjectId(item["id"])},
                                       {"$set": {"ladder_started_at": old, "next_alert_at": old}})
    await esc_svc.claim_escalation(item["id"], pro)
    await esc_svc.release_professional(pro)
    d = await _doc(db, item["id"])
    assert d["status"] == "open" and d["acked_at"] is None and d["ladder_started_at"] > old + timedelta(hours=1)
    await handoff.sweep(datetime.utcnow() + timedelta(seconds=1))
    assert (await _doc(db, item["id"]))["status"] == "open"


async def test_abandoned_ack_can_be_reacked(db, sent):  # I1
    pro = await _pro(db)
    item, _ = await esc_svc.create_escalation("s1", "m1", priority="high")
    t0 = (await _doc(db, item["id"]))["ladder_started_at"]
    await handoff.advance(item["id"], t0)
    await esc_svc.ack_escalation(item["id"], pro)
    acked_at = (await _doc(db, item["id"]))["acked_at"]
    assert await handoff.advance(item["id"], acked_at + timedelta(seconds=181))
    d = await _doc(db, item["id"])
    assert d["acked_at"] is None and d["first_acked_at"] == acked_at
    assert sent["alerts"][-1][1] is None  # resumed alert is shown on dashboards
    assert (await esc_svc.ack_escalation(item["id"], pro))["acked_at"] is not None


async def test_unset_availability_is_busy_not_on_call(db):  # I2
    p = await _pro(db, availability=None)
    assert await prof.recipients("on_call") == [] and await prof.recipients("everyone") == [p]


async def test_unset_availability_is_on_call_only_while_dashboard_open(db, monkeypatch):
    from app.utils.websocket import manager
    p = await _pro(db, availability=None)
    busy = await _pro(db, availability="busy")
    monkeypatch.setattr(manager, "professional_ids", {p, busy})
    assert await prof.recipients("on_call") == [p]  # watching + never set = on call; busy stays busy
    monkeypatch.setattr(manager, "professional_ids", set())
    assert await prof.recipients("on_call") == []


async def test_slow_channel_does_not_serialise_recipients(db, monkeypatch):  # I3
    async def slow_push(user_id, payload):
        await asyncio.sleep(0.3)
        return [(True, "")]
    monkeypatch.setattr(alerts, "_push", slow_push)

    async def fake_send(message, user_id):
        return None
    monkeypatch.setattr(alerts.manager, "send_personal_message", fake_send)
    ids = [await _pro(db) for _ in range(5)]
    t = time.perf_counter()
    await alerts.send_alert({"priority": "high", "reason": "x"}, ids, 1)
    assert time.perf_counter() - t < 1.0


async def test_no_member_fallback_after_a_counsellor_joined(db, sent, monkeypatch):  # I5
    pro = await _pro(db, availability="away")  # nobody on call -> fallback in the first step
    item, _ = await esc_svc.create_escalation("s1", "m1", priority="high")

    async def claim_during_alert(esc, rids, step):
        await esc_svc.claim_escalation(item["id"], pro)
        return []
    monkeypatch.setattr(handoff, "send_alert", claim_during_alert)
    await handoff.advance(item["id"], (await _doc(db, item["id"]))["ladder_started_at"])
    assert "fallback" not in sent["member"] and sent["member_push"] == []
