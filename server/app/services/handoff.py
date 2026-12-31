"""
Handoff ladder runtime: atomic step advance, the restart-safe sweeper, and the
member-facing `handoff_status` events.

All ladder state lives on the escalation document, so a restart loses nothing:
the sweeper simply finds items whose `next_alert_at` has passed. Each step is
claimed with a conditional update on the state that was read, so two ticks, two
workers or a racing ack can never send the same step twice.
"""
import asyncio
from datetime import datetime
from typing import Optional

from bson import ObjectId
from pymongo import ReturnDocument

from app.services.alerts import send_alert, send_member_push
from app.services.handoff_ladder import LadderConfig, next_action
from app.services.professionals import on_call_count, recipients
from app.utils.database import get_collection
from app.utils.websocket import manager


SWEEP_WAIT_S = 20.0
MEMBER_GRACE_S = 3.0  # how long the member's status waits for the counsellor alerts to go out
_SLOW: set = set()  # strong references to steps still sending after a sweep moved on


def _clean(doc: dict) -> dict:
    doc = dict(doc)
    if "_id" in doc:
        doc["id"] = str(doc.pop("_id"))
    return doc


async def _counsellor_name(user_id: Optional[str]) -> Optional[str]:
    if not user_id:
        return None
    try:
        u = await get_collection("users").find_one({"_id": ObjectId(user_id)}, {"full_name": 1, "username": 1})
    except Exception:  # noqa: BLE001
        return None
    return (u or {}).get("full_name") or (u or {}).get("username")


async def notify_member(esc: dict, state: str) -> None:
    """Tell the member where their handoff stands (high priority only: lower stages are
    quiet clinician flags while Aria keeps engaging, and must not alarm the member)."""
    if esc.get("priority") != "high":
        return
    msg = {"type": "handoff_status", "session_id": esc.get("session_id"),
           "escalation_id": esc.get("id"), "state": state, "since": datetime.utcnow()}
    if state in ("acknowledged", "joined"):
        msg["counsellor_name"] = await _counsellor_name(esc.get("acked_by") or esc.get("claimed_by"))
    await manager.send_personal_message(msg, esc["user_id"])


async def advance(esc_id: str, now: Optional[datetime] = None) -> bool:
    """Fire the ladder step that is due for one escalation, at most once. True if it fired."""
    now = now or datetime.utcnow()
    col = get_collection("escalations")
    esc = await col.find_one({"_id": ObjectId(esc_id)})
    if not esc:
        return False
    act = next_action(esc, now, await on_call_count(), LadderConfig.from_settings())
    if act is None:
        due = esc.get("next_alert_at")
        if due is not None and due <= now:
            # Due but nothing to send (low, or an acked medium): stop being due forever.
            await col.update_one({"_id": esc["_id"], "next_alert_at": due}, {"$set": {"next_alert_at": None}})
        return False
    upd = {"ladder_step": act.step, "next_alert_at": act.next_alert_at,
           "sla_breached": bool(esc.get("sla_breached") or act.sla_breached)}
    if act.expire:
        upd.update(status="expired", closed_at=now, next_alert_at=None)
    if act.fallback:
        upd["fallback_shown_at"] = now
    if esc.get("acked_at"):
        # The ack window passed without a join: the ladder resumes, and anyone may ack again
        # (first_acked_at keeps the original for metrics).
        upd.update(acked_at=None, acked_by=None)
    won = await col.find_one_and_update(
        {"_id": esc["_id"], "status": "open", "ladder_step": esc.get("ladder_step", 0),
         "next_alert_at": esc.get("next_alert_at"), "acked_at": esc.get("acked_at")},
        {"$set": upd}, return_document=ReturnDocument.AFTER)
    if won is None:
        return False  # another tick/worker/ack got there first
    item = _clean(won)
    if act.expire:
        await manager.notify_professionals({"type": "escalation", "item": item})
        return True
    # Alerts go out first, but the member never waits long for them: after MEMBER_GRACE_S
    # their status (and, at the fallback step, the helplines) is sent while a slow email or
    # push service is still working.
    alerting = asyncio.ensure_future(send_alert(item, await recipients(act.audience), act.step))
    await asyncio.wait({alerting}, timeout=MEMBER_GRACE_S)
    # A counsellor may have joined while alerts went out: never tell the member
    # "delayed" (or anything) on a session a human now holds.
    if await col.find_one({"_id": esc["_id"], "status": "open"}, {"_id": 1}):
        if esc.get("ladder_step", 0) == 0:
            await notify_member(item, "alerted")
        if act.fallback:
            await notify_member(item, "fallback")
            if item.get("priority") == "high":
                try:
                    await send_member_push(item["user_id"], "Talk to someone right now",
                                           "Our counsellor is delayed. Free helplines are answering now.")
                except Exception as e:  # noqa: BLE001
                    print(f"⚠ member push failed: {type(e).__name__}")
    try:
        records = await alerting
    except Exception as e:  # noqa: BLE001
        print(f"⚠ handoff alert error: {type(e).__name__}: {e}")
        records = []
    if records:
        await col.update_one({"_id": esc["_id"]}, {"$push": {"alerts": {"$each": records}}})
    return True


async def sweep(now: Optional[datetime] = None) -> int:
    """Advance every open escalation whose next alert is due. Returns how many fired."""
    now = now or datetime.utcnow()
    due = await get_collection("escalations").find(
        {"status": "open", "priority": {"$in": ["high", "medium"]}, "next_alert_at": {"$ne": None, "$lte": now}},
        {"_id": 1}).sort("next_alert_at", 1).to_list(length=500)
    # Concurrently: one slow channel on one escalation must not delay the others. A step that is
    # still sending after SWEEP_WAIT_S is left to finish in the background (never cancelled: its
    # state is already written), so the sweeper keeps ticking for everyone else.
    if not due:
        return 0
    tasks = [asyncio.ensure_future(advance(str(d["_id"]), now)) for d in due]
    done, pending = await asyncio.wait(tasks, timeout=SWEEP_WAIT_S)
    for t in pending:
        _SLOW.add(t)
        t.add_done_callback(_SLOW.discard)
    fired = 0
    for t in done:
        if t.exception() is not None:
            print(f"⚠ handoff advance error: {t.exception()}")
        elif t.result() is True:
            fired += 1
    return fired


async def alert_claimer(session_id: str) -> None:
    """The member wrote in a claimed chat while its counsellor is not connected: reach the
    counsellor on their other channels (push, email)."""
    esc = await get_collection("escalations").find_one({"session_id": session_id, "status": "claimed"})
    if not esc or not esc.get("claimed_by"):
        return
    records = await send_alert(_clean(esc), [esc["claimed_by"]], esc.get("ladder_step", 0))
    if records:
        await get_collection("escalations").update_one({"_id": esc["_id"]}, {"$push": {"alerts": {"$each": records}}})


async def run_sweeper(interval_s: float = 5.0) -> None:
    """Background loop started in the FastAPI lifespan."""
    from app.services.escalation import reopen_abandoned
    while True:
        try:
            await sweep()
            await reopen_abandoned()
        except asyncio.CancelledError:
            raise
        except Exception as e:  # noqa: BLE001 - the sweeper must outlive any one bad item
            print(f"⚠ handoff sweeper error: {e}")
        await asyncio.sleep(interval_s)


async def member_status(user_id: str) -> Optional[dict]:
    """The member's current high-priority handoff (for next-visit delivery), or None."""
    esc = await get_collection("escalations").find_one(
        {"user_id": user_id, "priority": "high", "status": {"$in": ["open", "claimed"]}},
        sort=[("created_at", -1)])
    if not esc:
        return None
    if esc["status"] == "claimed":
        state = "joined"
    elif esc.get("fallback_shown_at"):
        state = "fallback"
    elif esc.get("acked_at"):
        state = "acknowledged"
    else:
        state = "alerted"
    from app.services.brain import _resolve_region
    from prompts.templates import CRISIS_RESOURCES, emergency_number, normalize_region
    profile = await get_collection("profiles").find_one({"user_id": user_id})
    region = normalize_region(_resolve_region(profile))
    lines = CRISIS_RESOURCES.get(region, CRISIS_RESOURCES["international"])
    return {"escalation_id": str(esc["_id"]), "session_id": esc.get("session_id"), "state": state,
            "since": esc.get("ladder_started_at"), "fallback_shown_at": esc.get("fallback_shown_at"),
            "counsellor_name": await _counsellor_name(esc.get("claimed_by") or esc.get("acked_by")),
            "region": region, "emergency": emergency_number(region),
            "resources": [{"name": k, "contact": v} for k, v in lines.items()]}
