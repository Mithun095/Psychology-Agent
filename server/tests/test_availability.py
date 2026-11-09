import pytest

from app.services import professionals as prof

pytestmark = pytest.mark.anyio


async def _user(db, name, role="professional", verified=True, active=True, availability=None):
    doc = {"username": name, "role": role, "is_verified": verified, "is_active": active}
    if availability:
        doc["availability"] = availability
    return str((await db["users"].insert_one(doc)).inserted_id)


async def test_explicitly_available_is_on_call(db):
    p = await _user(db, "p1", availability="available")
    await _user(db, "p2")  # never set: busy, not on call (spec §5.2)
    assert await prof.recipients("on_call") == [p] and await prof.on_call_count() == 1


async def test_away_excluded_everywhere(db):
    await _user(db, "p1", availability="away")
    assert await prof.recipients("on_call") == [] and await prof.recipients("everyone") == []


async def test_busy_only_in_everyone(db):
    p = await _user(db, "p1", availability="busy")
    assert await prof.recipients("on_call") == [] and await prof.recipients("everyone") == [p]


async def test_unverified_or_inactive_professional_never_a_recipient(db):
    await _user(db, "p1", verified=False)
    await _user(db, "p2", active=False)
    assert await prof.recipients("everyone") == []


async def test_admins_only_in_everyone(db):
    a = await _user(db, "a1", role="admin", verified=False)
    assert await prof.recipients("on_call") == [] and await prof.recipients("everyone") == [a]


async def test_set_availability_rejects_unknown_value(db):
    p = await _user(db, "p1", availability="available")
    await prof.set_availability(p, "busy")
    assert await prof.recipients("on_call") == []
    with pytest.raises(ValueError):
        await prof.set_availability(p, "sleeping")
