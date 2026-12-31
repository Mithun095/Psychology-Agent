import pytest
from bson import ObjectId

from app.config import settings
from app.services import alerts
from app.utils.websocket import manager

pytestmark = pytest.mark.anyio
ESC = {"id": "e1", "priority": "high", "reason": "imminent", "session_id": "s1", "user_id": "m1"}


class _Gone(Exception):
    pass


@pytest.fixture
def channels(monkeypatch):
    log = {"push": [], "email": [], "ws": [], "push_fail": set(), "gone": set()}

    def fake_webpush(subscription_info, data, vapid_private_key, vapid_claims, **_opts):
        ep = subscription_info["endpoint"]
        if ep in log["gone"]:
            raise alerts.WebPushException("gone", response=type("R", (), {"status_code": 410})())
        if ep in log["push_fail"]:
            raise RuntimeError("push down")
        log["push"].append(ep)

    class FakeSMTP:
        def __init__(self, host, port, timeout=None):
            pass
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False
        def starttls(self):
            pass
        def login(self, u, p):
            pass
        def send_message(self, msg):
            log["email"].append(msg["To"])

    async def fake_send(message, user_id):
        log["ws"].append((message["type"], user_id))

    monkeypatch.setattr(alerts, "webpush", fake_webpush)
    monkeypatch.setattr(alerts.smtplib, "SMTP", FakeSMTP)
    monkeypatch.setattr(manager, "send_personal_message", fake_send)
    monkeypatch.setattr(settings, "VAPID_PRIVATE_KEY", "priv", raising=False)
    monkeypatch.setattr(settings, "VAPID_PUBLIC_KEY", "pub", raising=False)
    monkeypatch.setattr(settings, "SMTP_HOST", "smtp.test", raising=False)
    monkeypatch.setattr(settings, "SMTP_FROM", "alerts@test", raising=False)
    return log


async def _pro(db, email="p@x.org"):
    return str((await db["users"].insert_one({"username": "p", "email": email})).inserted_id)


async def _sub(db, uid, endpoint):
    await db["push_subscriptions"].insert_one({"user_id": uid, "endpoint": endpoint,
                                               "keys": {"p256dh": "k", "auth": "a"}})


async def test_dashboard_push_email_each_recorded(db, channels):
    p = await _pro(db)
    await _sub(db, p, "https://push/1")
    recs = await alerts.send_alert(ESC, [p], step=1)
    assert {r["channel"] for r in recs} == {"dashboard", "push", "email"}
    assert all(r["recipient_id"] == p and r["step"] == 1 for r in recs)
    assert channels["ws"] == [("escalation_alert", p)] and channels["push"] == ["https://push/1"]
    assert channels["email"] == ["p@x.org"]


async def test_one_channel_failure_does_not_block_others(db, channels):
    p = await _pro(db)
    await _sub(db, p, "https://push/bad")
    channels["push_fail"].add("https://push/bad")
    recs = await alerts.send_alert(ESC, [p], step=1)
    by = {r["channel"]: r for r in recs}
    assert by["push"]["ok"] is False and "push down" in by["push"]["error"]
    assert by["email"]["ok"] is True


async def test_gone_subscription_is_deleted(db, channels):
    p = await _pro(db)
    await _sub(db, p, "https://push/gone")
    channels["gone"].add("https://push/gone")
    await alerts.send_alert(ESC, [p], step=1)
    assert await db["push_subscriptions"].count_documents({}) == 0


async def test_unconfigured_channels_are_skipped(db, channels, monkeypatch):
    monkeypatch.setattr(settings, "VAPID_PRIVATE_KEY", "", raising=False)
    monkeypatch.setattr(settings, "SMTP_HOST", "", raising=False)
    p = await _pro(db)
    await _sub(db, p, "https://push/1")
    recs = await alerts.send_alert(ESC, [p], step=1)
    assert {r["channel"] for r in recs} == {"dashboard"}


async def test_subscription_upsert_by_endpoint(db):
    await alerts.save_subscription("u1", {"endpoint": "https://push/1", "keys": {"p256dh": "a", "auth": "b"}})
    await alerts.save_subscription("u1", {"endpoint": "https://push/1", "keys": {"p256dh": "c", "auth": "d"}})
    docs = await db["push_subscriptions"].find({}).to_list(10)
    assert len(docs) == 1 and docs[0]["keys"]["p256dh"] == "c"
