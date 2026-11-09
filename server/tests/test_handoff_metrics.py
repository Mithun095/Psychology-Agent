from datetime import datetime, timedelta

import pytest

from app.services.handoff_metrics import handoff_metrics

pytestmark = pytest.mark.anyio
T0 = datetime(2026, 11, 8, 10, 0, 0)


def _e(sid, status="closed", ack_s=None, claim_s=None, **kw):
    d = {"session_id": sid, "user_id": "m", "priority": "high", "status": status,
         "ladder_started_at": T0, "created_at": T0, **kw}
    if ack_s is not None:
        d["acked_at"] = T0 + timedelta(seconds=ack_s)
    if claim_s is not None:
        d["claimed_at"] = T0 + timedelta(seconds=claim_s)
    return d


async def test_metrics_from_fixture_escalations(db):
    await db["escalations"].insert_many([
        _e("a", ack_s=20, claim_s=40),
        _e("b", ack_s=50, claim_s=70),
        _e("c", ack_s=90, claim_s=100, fallback_shown_at=T0 + timedelta(seconds=180)),
        _e("d", status="expired"),
        _e("e", status="dismissed"),
    ])
    m = (await handoff_metrics(T0 - timedelta(hours=1), T0 + timedelta(hours=1)))["high"]
    assert m["count"] == 5 and m["ack_p50_s"] == 50 and m["claim_p50_s"] == 70
    assert m["within_sla_pct"] == 50.0       # 2 of 4 non-dismissed acked within 60 s
    assert (m["missed_count"], m["dismissed_count"], m["fallback_count"]) == (1, 1, 1)


async def test_window_excludes_other_dates(db):
    await db["escalations"].insert_one(_e("a", ack_s=10))
    assert await handoff_metrics(T0 + timedelta(days=1), T0 + timedelta(days=2)) == {}


async def test_cleared_abandoned_ack_still_counts_as_first_ack(db):
    await db["escalations"].insert_one(_e("a", status="open", first_acked_at=T0 + timedelta(seconds=30)))
    m = (await handoff_metrics(T0 - timedelta(hours=1), T0 + timedelta(hours=1)))["high"]
    assert m["ack_p50_s"] == 30 and m["missed_count"] == 0
