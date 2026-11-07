from datetime import datetime

import pytest

from app.services import escalation as esc_svc
from app.services import handoff

pytestmark = pytest.mark.anyio


@pytest.fixture(autouse=True)
def _no_kick(monkeypatch):
    monkeypatch.setattr(esc_svc, "_kick_ladder", lambda _id: None)


async def test_handoff_status_returns_fallback_with_region_lines(db):
    await db["profiles"].insert_one({"user_id": "m1", "region": "india"})
    await esc_svc.create_escalation("s1", "m1", priority="high")
    await db["escalations"].update_one({"session_id": "s1"}, {"$set": {"fallback_shown_at": datetime.utcnow()}})
    st = await handoff.member_status("m1")
    assert st["state"] == "fallback" and st["emergency"] == "112"
    assert any("14416" in r["contact"] for r in st["resources"])


async def test_acknowledged_and_joined_states(db):
    item, _ = await esc_svc.create_escalation("s1", "m1", priority="high")
    await esc_svc.ack_escalation(item["id"], "pro1")
    assert (await handoff.member_status("m1"))["state"] == "acknowledged"
    await esc_svc.claim_escalation(item["id"], "pro1")
    assert (await handoff.member_status("m1"))["state"] == "joined"


async def test_no_open_escalation_returns_null(db):
    assert await handoff.member_status("m1") is None
    await esc_svc.create_escalation("s1", "m1", priority="medium")
    assert await handoff.member_status("m1") is None  # quiet flag, not shown to the member
