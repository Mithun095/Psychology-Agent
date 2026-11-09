import pytest


@pytest.mark.anyio
async def test_db_roundtrip(db):
    await db["escalations"].insert_one({"session_id": "s1", "status": "open"})
    assert (await db["escalations"].find_one({"session_id": "s1"}))["status"] == "open"
