"""Fixes from the clinician/admin end-to-end pass: names on the member's share list and
access log, and the clinician's calendar file naming the member (with CRLF lines)."""
from datetime import datetime, timedelta

import pytest

from app.services import consent as consent_svc

pytestmark = pytest.mark.anyio


async def _pro(db, name="Dr Rao"):
    res = await db["users"].insert_one({"username": "drrao", "display_name": name,
                                        "role": "professional", "is_verified": True})
    return str(res.inserted_id)


async def test_shares_and_access_log_carry_names(db):
    pid = await _pro(db)
    await consent_svc.grant_consent("m1", pid, ["profile"])
    await consent_svc.log_access(pid, "professional", "m1", "profile")
    assert (await consent_svc.list_my_consents("m1"))[0]["professional_name"] == "Dr Rao"
    assert (await consent_svc.list_access_logs("m1"))[0]["accessor_name"] == "Dr Rao"


async def test_ics_names_the_other_party_with_crlf(db):
    from app.api.v1.appointments import get_ics
    pid = await _pro(db)
    mid = str((await db["users"].insert_one({"username": "mem", "display_name": "Asha"})).inserted_id)
    aid = (await db["appointments"].insert_one({
        "user_id": mid, "professional_id": pid, "status": "confirmed", "note": "",
        "preferred_date": datetime.utcnow() + timedelta(days=2)})).inserted_id
    pro_ics = (await get_ics(str(aid), {"id": pid})).body.decode()
    member_ics = (await get_ics(str(aid), {"id": mid})).body.decode()
    assert "SUMMARY:Therapy Session with Asha\r\n" in pro_ics
    assert "SUMMARY:Therapy Session with Dr Rao\r\n" in member_ics
    assert "\n" not in pro_ics.replace("\r\n", "")
