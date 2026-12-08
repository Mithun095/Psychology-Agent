"""Regression tests for the production-readiness audit (proxy IP, body cap, headers,
login throttling, account deletion cutting live sockets, weak per-user locks)."""
import gc

import httpx
import pytest
from bson import ObjectId
from fastapi import FastAPI, Request

from app.utils import ratelimit
from app.utils.http_guard import HttpGuard, MAX_BODY
from app.utils.websocket import manager

pytestmark = pytest.mark.anyio


class _Req:
    def __init__(self, xff=None, peer="10.0.0.1"):
        self.headers = {"x-forwarded-for": xff} if xff else {}
        self.client = type("C", (), {"host": peer})()


def test_client_ip_is_the_resolved_peer():
    # uvicorn (proxy headers on) has already resolved the client; we must not re-parse XFF.
    assert ratelimit.client_ip(_Req("6.6.6.6, 203.0.113.9", peer="198.51.100.4")) == "198.51.100.4"
    assert ratelimit.client_ip(_Req()) == "10.0.0.1"


def _guarded_app():
    inner = FastAPI()

    @inner.post("/echo")
    async def echo(request: Request):
        return {"n": len(await request.body())}

    return HttpGuard(inner)


async def test_body_cap_and_security_headers():
    transport = httpx.ASGITransport(app=_guarded_app())
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as c:
        ok = await c.post("/echo", content=b"x" * 10)
        assert ok.status_code == 200 and ok.json() == {"n": 10}
        assert ok.headers["x-content-type-options"] == "nosniff"
        assert ok.headers["cache-control"] == "no-store"

        big = await c.post("/echo", content=b"x" * (MAX_BODY + 1))
        assert big.status_code == 413

        async def chunks():  # chunked: no Content-Length to pre-check
            for _ in range(3):
                yield b"x" * (MAX_BODY // 2)
        chunked = await c.post("/echo", content=chunks())
        assert chunked.status_code == 413


async def test_login_is_throttled_per_ip_and_username(db, monkeypatch):
    from app.api.v1 import auth
    monkeypatch.setattr(ratelimit, "login_limiter", ratelimit.SlidingWindowLimiter(3, 60))
    monkeypatch.setattr(auth, "login_limiter", ratelimit.login_limiter)
    app = FastAPI()
    app.include_router(auth.router, prefix="/auth")
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://t") as c:
        codes = [(await c.post("/auth/login", json={"username": "Nobody", "password": "x"})).status_code
                 for _ in range(4)]
        assert codes == [401, 401, 401, 429]
        # Someone else's account from the same network is not locked by this.
        r = await c.post("/auth/login", json={"username": "other", "password": "x"})
        assert r.status_code == 401


async def test_login_cap_per_account_survives_a_spoofed_ip(db, monkeypatch):
    from app.api.v1 import auth
    monkeypatch.setattr(auth, "login_limiter", ratelimit.SlidingWindowLimiter(3, 60))
    monkeypatch.setattr(auth, "login_account_limiter", ratelimit.SlidingWindowLimiter(5, 60))
    app = FastAPI()
    app.include_router(auth.router, prefix="/auth")
    codes = []
    for i in range(6):  # a fresh (spoofed) address for every guess
        transport = httpx.ASGITransport(app=app, client=(f"10.9.8.{i}", 1234))
        async with httpx.AsyncClient(transport=transport, base_url="http://t") as c:
            codes.append((await c.post("/auth/login", json={"username": "Target", "password": "x"})).status_code)
    assert codes == [401] * 5 + [429]


class _FakeWS:
    def __init__(self):
        self.closed = None

    async def close(self, code=1000):
        self.closed = code


async def test_account_deletion_cuts_live_sockets_and_push_subs(db):
    from app.services.account import delete_user_data
    uid = str((await db["users"].insert_one({"username": f"u{ObjectId()}"})).inserted_id)
    await db["push_subscriptions"].insert_one({"user_id": uid, "endpoint": "https://push.example/x"})
    await db["care_notes"].insert_one({"user_id": uid, "session_id": "s1", "text": "counsellor note"})
    ws = _FakeWS()
    manager.active_connections[uid] = [ws]
    manager.register_professional(uid)

    await delete_user_data(uid)

    assert ws.closed == 1008
    assert uid not in manager.active_connections and uid not in manager.professional_ids
    assert await db["push_subscriptions"].count_documents({"user_id": uid}) == 0
    assert await db["care_notes"].count_documents({"user_id": uid}) == 0  # clinical notes go too


async def test_unverify_drops_professional_feed(db):
    from app.services.admin import set_professional_verified
    uid = str((await db["users"].insert_one(
        {"username": f"p{ObjectId()}", "role": "professional", "is_verified": True})).inserted_id)
    ws = _FakeWS()
    manager.active_connections[uid] = [ws]
    manager.register_professional(uid)

    await set_professional_verified(uid, False)

    assert ws.closed == 1008 and uid not in manager.professional_ids


def test_profile_locks_are_released_when_idle():
    from app.services import profile
    profile._profile_lock("someone")
    gc.collect()
    assert "someone" not in profile._profile_locks


async def test_account_deletion_waits_for_in_flight_turn(db, monkeypatch):
    import asyncio
    from app.api.v1 import chat, users
    calls = []

    async def fake_delete(uid):
        calls.append("deleted")
        return {"deleted": True}

    monkeypatch.setattr(users, "delete_user_data", fake_delete)
    lock = chat._turn_lock("u1")
    await lock.acquire()  # a turn is mid-brain
    task = asyncio.create_task(users.delete_my_account({"id": "u1"}))
    await asyncio.sleep(0.05)
    assert calls == []  # deletion waits for the turn
    calls.append("turn done")
    lock.release()
    await task
    assert calls == ["turn done", "deleted"]
