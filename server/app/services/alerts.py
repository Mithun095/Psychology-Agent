"""
Alert fan-out for the handoff ladder: dashboard WebSocket, Web Push, email.

Every attempt is returned as a record for `escalation.alerts`; a failing channel
never blocks the others and nothing here raises. Push needs VAPID keys and email
needs SMTP settings; an unconfigured channel is skipped (no record).
"""
import asyncio
import json
import smtplib
from datetime import datetime
from email.message import EmailMessage
from typing import List

from bson import ObjectId
from pywebpush import WebPushException, webpush

from app.config import settings
from app.utils.database import get_collection
from app.utils.websocket import manager


def _rec(step: int, channel: str, rid: str, ok: bool, error: str = "") -> dict:
    return {"at": datetime.utcnow(), "step": step, "channel": channel, "recipient_id": rid,
            "ok": ok, "error": error[:200]}


async def save_subscription(user_id: str, sub: dict) -> None:
    await get_collection("push_subscriptions").update_one(
        {"endpoint": sub["endpoint"]},
        {"$set": {"user_id": user_id, "endpoint": sub["endpoint"], "keys": sub.get("keys", {}),
                  "updated_at": datetime.utcnow()}},
        upsert=True)


async def delete_subscription(user_id: str, endpoint: str) -> None:
    await get_collection("push_subscriptions").delete_one({"user_id": user_id, "endpoint": endpoint})


async def _push(user_id: str, payload: dict) -> List[tuple]:
    """Send to every subscription of a user; returns [(ok, error)]; prunes gone endpoints."""
    if not settings.VAPID_PRIVATE_KEY:
        return []
    out = []
    subs = await get_collection("push_subscriptions").find({"user_id": user_id}).to_list(length=20)
    for sub in subs:
        try:
            await asyncio.to_thread(
                webpush, subscription_info={"endpoint": sub["endpoint"], "keys": sub.get("keys", {})},
                data=json.dumps(payload), vapid_private_key=settings.VAPID_PRIVATE_KEY,
                vapid_claims={"sub": settings.VAPID_SUBJECT},
                # Without a timeout one dead endpoint blocks its caller for ever. TTL 0 (the library's
                # default) drops the alert if the phone is offline at that instant: hold it for 10 min.
                timeout=10, ttl=600, headers={"Urgency": "high"})
            out.append((True, ""))
        except WebPushException as e:
            if getattr(getattr(e, "response", None), "status_code", None) in (404, 410):
                await get_collection("push_subscriptions").delete_one({"_id": sub["_id"]})
            out.append((False, f"push: {e}"))
        except Exception as e:  # noqa: BLE001 - one channel must never block the others
            out.append((False, f"push: {e}"))
    return out


def _send_email(to: str, subject: str, body: str) -> None:
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = settings.SMTP_FROM, to, subject
    msg.set_content(body)
    with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15) as s:
        s.starttls()
        if settings.SMTP_USER:
            s.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
        s.send_message(msg)


async def send_alert(esc: dict, recipient_ids: List[str], step: int) -> List[dict]:
    title = f"{esc.get('priority', 'high').upper()} priority: a member needs a counsellor"
    body = f"{esc.get('reason', 'Escalation')}. Open the dashboard to respond."
    url = f"{settings.PUBLIC_WEB_URL}/pro"

    async def one(rid: str) -> List[dict]:
        records = []
        try:
            user = await get_collection("users").find_one({"_id": ObjectId(rid)}, {"email": 1, "role": 1})
        except Exception:  # noqa: BLE001 - malformed id: treat as unknown
            user = None
        # Admins have no live dashboard feed: don't log a guaranteed "failed" delivery for them.
        if (user or {}).get("role") != "admin":
            try:
                await manager.send_personal_message({"type": "escalation_alert", "item": esc, "step": step}, rid)
                records.append(_rec(step, "dashboard", rid, rid in manager.active_connections))
            except Exception as e:  # noqa: BLE001
                records.append(_rec(step, "dashboard", rid, False, str(e)))
        for ok, err in await _push(rid, {"title": title, "body": body, "url": url}):
            records.append(_rec(step, "push", rid, ok, err))
        if settings.SMTP_HOST:
            try:
                if user and user.get("email"):
                    await asyncio.to_thread(_send_email, user["email"], title, f"{body}\n\n{url}")
                    records.append(_rec(step, "email", rid, True))
            except Exception as e:  # noqa: BLE001
                records.append(_rec(step, "email", rid, False, str(e)))
        return records

    # Recipients in parallel: a slow SMTP or push service must not delay the next person.
    return [r for recs in await asyncio.gather(*(one(rid) for rid in recipient_ids)) for r in recs]


async def send_member_push(user_id: str, title: str, body: str) -> None:
    await _push(user_id, {"title": title, "body": body, "url": f"{settings.PUBLIC_WEB_URL}/chat"})
