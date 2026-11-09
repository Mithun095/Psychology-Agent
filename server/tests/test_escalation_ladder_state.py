import asyncio
from datetime import datetime, timedelta

import pytest

from app.services import escalation as svc

pytestmark = pytest.mark.anyio


@pytest.fixture(autouse=True)
def _no_kick(monkeypatch):
    # These tests assert raw ladder state; the real first-step kick (a background
    # handoff.advance) would race them and move ladder_step 0 -> 1.
    monkeypatch.setattr(svc, "_kick_ladder", lambda _id: None)


async def test_insert_starts_ladder(db):
    item, changed = await svc.create_escalation("s1", "u1", priority="high")
    doc = await db["escalations"].find_one({"session_id": "s1"})
    assert changed and doc["ladder_step"] == 0
    assert doc["ladder_started_at"] is not None and doc["next_alert_at"] == doc["ladder_started_at"]


async def test_priority_raise_restarts_ladder_clock(db):
    old = datetime.utcnow() - timedelta(days=1)
    await svc.create_escalation("s1", "u1", priority="low")
    await db["escalations"].update_one({"session_id": "s1"},
                                       {"$set": {"ladder_started_at": old, "ladder_step": 2}})
    item, changed = await svc.create_escalation("s1", "u1", priority="high")
    doc = await db["escalations"].find_one({"session_id": "s1"})
    assert changed and doc["priority"] == "high" and doc["ladder_step"] == 0
    assert doc["ladder_started_at"] > old + timedelta(hours=23)


async def test_same_priority_does_not_restart(db):
    await svc.create_escalation("s1", "u1", priority="high")
    await db["escalations"].update_one({"session_id": "s1"}, {"$set": {"ladder_step": 2}})
    _, changed = await svc.create_escalation("s1", "u1", priority="high")
    assert not changed
    assert (await db["escalations"].find_one({"session_id": "s1"}))["ladder_step"] == 2


async def test_ack_is_atomic_and_idempotent(db):
    item, _ = await svc.create_escalation("s1", "u1", priority="high")
    a, b = await asyncio.gather(svc.ack_escalation(item["id"], "pro1"), svc.ack_escalation(item["id"], "pro2"))
    doc = await db["escalations"].find_one({"session_id": "s1"})
    assert doc["acked_by"] in ("pro1", "pro2") and a["acked_by"] == b["acked_by"] == doc["acked_by"]
    again = await svc.ack_escalation(item["id"], doc["acked_by"])
    assert again["acked_at"] == doc["acked_at"]
    assert doc["next_alert_at"] > doc["acked_at"]  # sweeper wakes when the claim window ends


async def test_claim_sets_ack(db):
    item, _ = await svc.create_escalation("s1", "u1", priority="high")
    claimed = await svc.claim_escalation(item["id"], "pro1")
    assert claimed["acked_by"] == "pro1" and claimed["acked_at"] is not None


async def test_dismiss_only_unclaimed(db):
    item, _ = await svc.create_escalation("s1", "u1", priority="high")
    d = await svc.dismiss_escalation(item["id"], "admin1", "test alert")
    assert d["status"] == "dismissed" and d["dismiss_reason"] == "test alert"
    item2, _ = await svc.create_escalation("s2", "u2", priority="high")
    await svc.claim_escalation(item2["id"], "pro1")
    with pytest.raises(Exception):
        await svc.dismiss_escalation(item2["id"], "admin1", "x")


async def test_expired_frees_unique_index(db):
    item, _ = await svc.create_escalation("s1", "u1", priority="high")
    await db["escalations"].update_one({"session_id": "s1"}, {"$set": {"status": "expired"}})
    new, changed = await svc.create_escalation("s1", "u1", priority="high")
    assert changed and new["id"] != item["id"]
