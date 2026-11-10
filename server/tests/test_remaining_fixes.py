"""Remaining-issue fixes: sensitive labels, brief priority, share TTL, screener titles, admin alerts."""
from datetime import datetime, timedelta

import pytest
from bson import ObjectId

from app.services import profile as prof
from app.services import referral, consent, screeners, alerts

pytestmark = pytest.mark.anyio


async def test_only_substance_use_is_a_sensitive_category(db, monkeypatch):
    async def no_llm(*a, **k):
        return {}
    monkeypatch.setattr(prof, "refresh_profile_narrative", no_llm)
    res = {"mood": "sad", "crisis_level": "high", "analysis": {"signals": {
        "sensitive_categories": ["suicidal ideation", "self-harm", "42 CFR Part 2"]}}}
    card = await prof.update_profile_after_turn("u-sens", "x", "y", res)
    assert card["sensitive_categories"] == []
    res["analysis"]["signals"]["sensitive_categories"] = ["Substance use (alcohol)"]
    card = await prof.update_profile_after_turn("u-sens", "x", "y", res)
    assert card["sensitive_categories"] == ["substance-use"]


async def test_brief_states_real_priority(db, monkeypatch):
    seen = {}

    async def fake_write(background, transcript, reason, risk):
        seen["risk"] = risk
        return "brief"
    monkeypatch.setattr(referral, "write_brief", fake_write)
    await referral.build_brief("u-brief", None, "suicidal ideation (engage 1)")
    assert "PRIORITY: low" in seen["risk"] and "not an emergency" in seen["risk"]
    await referral.build_brief("u-brief", None, "immediate_human")
    assert "PRIORITY: high" in seen["risk"]


async def test_share_grant_keeps_exact_remaining_time(db):
    owner = str((await db["users"].insert_one({"username": "owner1", "role": "user"})).inserted_id)
    pro = str((await db["users"].insert_one({"username": "pro1", "role": "professional", "is_verified": True})).inserted_id)
    tok = await consent.create_share_token(owner, ["profile"], ttl_hours=24)
    token = tok["token"] if isinstance(tok, dict) else tok
    grant = await consent.redeem_share_token(pro, token)
    expires = grant["expires_at"]
    if isinstance(expires, str):
        expires = datetime.fromisoformat(expires.replace("Z", ""))
    left = expires - datetime.utcnow()
    assert timedelta(hours=23, minutes=58) < left <= timedelta(hours=24)  # not rounded down to 23 h


async def test_screener_results_carry_title_and_max_for_every_reader(db):
    await screeners.submit_screener("u-scr", "phq9", [0] * 9)
    [r] = await screeners.list_results("u-scr")
    assert r["title"] and r["max_score"] == 27


async def test_admins_get_no_dashboard_delivery_record(db, monkeypatch):
    async def no_push(user_id, payload):
        return []
    monkeypatch.setattr(alerts, "_push", no_push)
    admin = str((await db["users"].insert_one({"username": "adm", "role": "admin"})).inserted_id)
    pro = str((await db["users"].insert_one({"username": "prx", "role": "professional", "is_verified": True})).inserted_id)
    records = await alerts.send_alert({"priority": "high", "reason": "x"}, [admin, pro], 1)
    channels = {(r.get("recipient_id") or r.get("user_id") or r.get("to"), r.get("channel")) for r in records}
    assert not any(rid == admin and ch == "dashboard" for rid, ch in channels)
    assert any(rid == pro and ch == "dashboard" for rid, ch in channels)
