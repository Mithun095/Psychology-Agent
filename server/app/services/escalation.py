"""
Escalation service — the crisis handoff queue.

create → (notify professionals) → claim (professional takes over the live session,
bot steps back) → close (control returns to the bot). One open escalation per
session at a time.
"""

from datetime import datetime, timedelta
from typing import List, Optional, Tuple

from bson import ObjectId
from fastapi import HTTPException, status
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from app.models.escalation import (
    EscalationModel,
    STATUS_OPEN,
    STATUS_CLAIMED,
    STATUS_CLOSED,
    STATUS_DISMISSED,
    STATUS_EXPIRED,
    PRIORITY_ORDER,
)
from app.utils.database import get_collection
from app.utils.websocket import manager


def _clean(doc: dict) -> dict:
    doc = dict(doc)
    if "_id" in doc:
        doc["id"] = str(doc.pop("_id"))
    return doc


async def _set_session_control(session_id: str, human_controlled: bool, professional_id: Optional[str]):
    await get_collection("sessions").update_one(
        {"session_id": session_id},
        {"$set": {"human_controlled": human_controlled,
                  "taken_over_by": professional_id,
                  "updated_at": datetime.utcnow()}},
    )


def _ladder_start(now: datetime, priority: str) -> dict:
    """A fresh ladder: new clock, no ack/fallback carried over from an earlier stage.
    Low items (quiet clinician flags) have no ladder, so they are never due."""
    return {"ladder_started_at": now, "ladder_step": 0,
            "next_alert_at": now if priority in ("high", "medium") else None,
            "acked_at": None, "acked_by": None, "first_acked_at": None,
            "fallback_shown_at": None, "sla_breached": False}


def _kick_ladder(esc_id: str) -> None:
    """Fire the ladder's first step now instead of waiting for the next sweeper tick."""
    from app.services import handoff
    from core.background import spawn
    spawn(handoff.advance(esc_id), "handoff ladder")


async def create_escalation(session_id: str, user_id: str, reason: str = "immediate_human",
                            priority: str = "high", mention_count: int = 0) -> Tuple[Optional[dict], bool]:
    """Queue an escalation for a session (one open/claimed item per session).

    An existing item is never downgraded, but IS raised (low → medium → high) when the
    situation worsens. Returns (item, changed) — notify clinicians only when changed.
    """
    escalations = get_collection("escalations")
    existing = await escalations.find_one(
        {"session_id": session_id, "status": {"$in": [STATUS_OPEN, STATUS_CLAIMED]}}
    )
    if existing:
        rank = PRIORITY_ORDER.index
        if rank(priority) <= rank(existing.get("priority", "high")):
            if mention_count > existing.get("mention_count", 0):
                await escalations.update_one({"_id": existing["_id"]},
                                             {"$set": {"mention_count": mention_count}})
                existing["mention_count"] = mention_count
            return _clean(existing), False
        # Conditional on a lower priority, so of N concurrent upgrades exactly one wins
        # (one clinician notification + one brief), the rest see no change.
        updated = await escalations.find_one_and_update(
            {"_id": existing["_id"], "priority": {"$in": PRIORITY_ORDER[:rank(priority)]}},
            {"$set": {"priority": priority, "reason": reason, "mention_count": mention_count,
                      "updated_at": datetime.utcnow(), **_ladder_start(datetime.utcnow(), priority)}},
            return_document=ReturnDocument.AFTER,
        )
        if updated is None:
            return _clean(await escalations.find_one({"_id": existing["_id"]}) or existing), False
        _kick_ladder(str(updated["_id"]))
        return _clean(updated), True
    doc = EscalationModel(session_id=session_id, user_id=user_id, reason=reason,
                          priority=priority, mention_count=mention_count, **_ladder_start(datetime.utcnow(), priority))
    try:
        res = await escalations.insert_one(doc.model_dump(by_alias=True))
    except DuplicateKeyError:
        # A concurrent turn inserted first (unique active index): upgrade that one instead.
        return await create_escalation(session_id, user_id, reason, priority, mention_count)
    _kick_ladder(str(res.inserted_id))
    return _clean(await escalations.find_one({"_id": res.inserted_id})), True


async def save_evidence(session_id: str, user_id: str, signs: List[dict]) -> None:
    """Keep the member's own words behind a flag, for the clinician who claims it.

    A separate collection, never the queue item: queue items are broadcast to every clinician.
    Each turn re-reads the chat, so repeats are merged; the newest 20 are kept."""
    if not signs:
        return
    col = get_collection("risk_evidence")
    now = datetime.utcnow()
    old = ((await col.find_one({"session_id": session_id})) or {}).get("signs", [])
    seen = {(s["sign"], s["quote"]) for s in old}
    new = [{"sign": s["sign"], "quote": s["quote"], "when": s.get("when", "current"), "at": now}
           for s in signs if (s["sign"], s["quote"]) not in seen]
    if new:
        await col.update_one({"session_id": session_id},
                             {"$set": {"user_id": user_id, "signs": (old + new)[-20:], "updated_at": now}}, upsert=True)


async def get_evidence(session_id: str) -> List[dict]:
    """Callers must check the claim first (professionals.view_transcript does)."""
    return ((await get_collection("risk_evidence").find_one({"session_id": session_id})) or {}).get("signs", [])


async def list_escalations(status_filter: Optional[str] = None, professional_id: Optional[str] = None) -> List[dict]:
    """List queue items (default: open + claimed, newest first).

    `closed` is history, not queue: only the hand-backs of `professional_id`, latest first."""
    if status_filter == STATUS_CLOSED:
        cursor = get_collection("escalations").find(
            {"status": STATUS_CLOSED, "claimed_by": professional_id}).sort(
            [("closed_at", -1), ("_id", -1)])  # _id breaks same-millisecond ties
        return [_clean(x) for x in await cursor.to_list(length=200)]
    query = {"status": status_filter} if status_filter else {"status": {"$in": [STATUS_OPEN, STATUS_CLAIMED]}}
    cursor = get_collection("escalations").find(query).sort("created_at", -1)
    items = [_clean(x) for x in await cursor.to_list(length=200)]
    # Highest priority first (stable: newest first within a priority).
    items.sort(key=lambda x: -PRIORITY_ORDER.index(x.get("priority", "high")))
    return items


async def _get(escalation_id: str) -> dict:
    try:
        oid = ObjectId(escalation_id)
    except Exception:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid escalation id")
    doc = await get_collection("escalations").find_one({"_id": oid})
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Escalation not found")
    return doc


async def claim_escalation(escalation_id: str, professional_id: str) -> dict:
    """A professional claims an escalation and takes over the live session."""
    escalations = get_collection("escalations")
    doc = await _get(escalation_id)
    # Atomic: only one professional can win an open escalation (re-claim is idempotent).
    try:
        claimed = await escalations.find_one_and_update(
            {"_id": doc["_id"], "$or": [
                {"status": STATUS_OPEN},
                # A missed (expired) alert can still be picked up late: better late than never.
                {"status": STATUS_EXPIRED},
                {"status": STATUS_CLAIMED, "claimed_by": professional_id},
            ]},
            [{"$set": {"status": STATUS_CLAIMED, "claimed_by": professional_id, "claimed_at": "$$NOW",
                       "member_waiting_since": None,
                       # Claim implies ack; keep an earlier ack (by anyone) as the time-to-ack.
                       "acked_at": {"$ifNull": ["$acked_at", "$$NOW"]},
                       "acked_by": {"$ifNull": ["$acked_by", professional_id]},
                       "first_acked_at": {"$ifNull": ["$first_acked_at", "$$NOW"]}}}],
            return_document=ReturnDocument.AFTER,
        )
    except DuplicateKeyError:  # late claim of an expired alert, but the session has a newer one
        raise HTTPException(status_code=status.HTTP_409_CONFLICT,
                            detail="This member has a newer alert in the queue. Please take that one.")
    if not claimed:
        doc = await _get(escalation_id)
        detail = {STATUS_CLOSED: "This escalation is already closed",
                  STATUS_DISMISSED: "This escalation was dismissed by an admin",
                  STATUS_CLAIMED: "Already claimed by another professional"}.get(
                      doc["status"], f"This escalation is {doc['status']}")
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=detail)
    await _set_session_control(claimed["session_id"], True, professional_id)
    return _clean(claimed)


async def ack_escalation(escalation_id: str, professional_id: str) -> dict:
    """"I'm on it": stops the ladder and tells the member someone is coming.

    Atomic and first-wins: a later ack (by anyone) returns the item unchanged. The
    sweeper wakes when the claim window ends, to resume the ladder if nobody joined."""
    from app.services.handoff_ladder import LadderConfig
    doc = await _get(escalation_id)
    now = datetime.utcnow()
    acked = await get_collection("escalations").find_one_and_update(
        {"_id": doc["_id"], "status": STATUS_OPEN, "acked_at": None},
        [{"$set": {"acked_at": now, "acked_by": professional_id,
                   "first_acked_at": {"$ifNull": ["$first_acked_at", now]},
                   "next_alert_at": now + timedelta(seconds=LadderConfig.from_settings().ack_claim_s)}}],
        return_document=ReturnDocument.AFTER,
    )
    if acked is None:
        current = await _get(escalation_id)
        if current["status"] not in (STATUS_OPEN, STATUS_CLAIMED):
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Escalation is {current['status']}")
        return _clean(current)
    from app.services import handoff
    await handoff.notify_member(_clean(acked), "acknowledged")
    return _clean(acked)


async def dismiss_escalation(escalation_id: str, admin_id: str, reason: str) -> dict:
    """An admin closes an unclaimed open item (duplicate, test). Not counted as missed."""
    doc = await _get(escalation_id)
    out = await get_collection("escalations").find_one_and_update(
        {"_id": doc["_id"], "status": STATUS_OPEN},
        {"$set": {"status": STATUS_DISMISSED, "dismissed_by": admin_id, "dismiss_reason": reason,
                  "closed_at": datetime.utcnow(), "next_alert_at": None}},
        return_document=ReturnDocument.AFTER,
    )
    if out is None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Only an unclaimed open escalation can be dismissed")
    return _clean(out)


async def close_escalation(escalation_id: str, professional_id: str) -> dict:
    """Close an escalation you claimed and hand control back to the bot.

    The returned doc carries `released` — whether the session was actually handed
    back (it isn't if another professional holds it)."""
    escalations = get_collection("escalations")
    doc = await _get(escalation_id)
    closed = await escalations.find_one_and_update(
        {"_id": doc["_id"], "status": STATUS_CLAIMED, "claimed_by": professional_id},
        {"$set": {"status": STATUS_CLOSED, "closed_at": datetime.utcnow()}},
        return_document=ReturnDocument.AFTER,
    )
    if not closed:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Not an escalation you have claimed")
    released = await _release_session(closed["session_id"], professional_id)
    return {**_clean(closed), "released": released}


async def _release_session(session_id: str, professional_id: str) -> bool:
    """Hand a session back to the bot — only if this professional still holds it."""
    res = await get_collection("sessions").update_one(
        {"session_id": session_id, "taken_over_by": professional_id},
        {"$set": {"human_controlled": False, "taken_over_by": None, "updated_at": datetime.utcnow()}},
    )
    return res.modified_count > 0


async def release_professional(professional_id: str) -> None:
    """A professional lost access (deleted / unverified): put their claims back in
    the open queue (a member in crisis must not silently drop off the radar),
    alert the remaining professionals, and hand held sessions back to the bot."""
    escalations = get_collection("escalations")
    reopened = await escalations.find(
        {"status": STATUS_CLAIMED, "claimed_by": professional_id}
    ).to_list(length=500)
    now = datetime.utcnow()
    for doc in reopened:
        # Back on the queue with a fresh ladder: an old clock would expire it on the next tick.
        res = await escalations.update_one(
            {"_id": doc["_id"], "status": STATUS_CLAIMED, "claimed_by": professional_id},
            {"$set": {"status": STATUS_OPEN, "claimed_by": None, "claimed_at": None,
                      **_ladder_start(now, doc.get("priority", "high"))}})
        if res.modified_count:
            _kick_ladder(str(doc["_id"]))
    held = await get_collection("sessions").find(
        {"taken_over_by": professional_id}, {"session_id": 1, "user_id": 1}
    ).to_list(length=500)
    for s in held:
        if await _release_session(s["session_id"], professional_id):
            await manager.send_personal_message(
                {"type": "control", "human_controlled": False, "session_id": s["session_id"]},
                s["user_id"],
            )
    manager.unregister_professional(professional_id)
    # Drop their live feed too: an open socket would otherwise sit silently unsubscribed
    # (no "disconnected" banner), and stay deaf even after a re-verify.
    for ws in list(manager.active_connections.get(professional_id, [])):
        try:
            await ws.close(code=1008)
        except Exception:  # noqa: BLE001 - already gone
            pass
        manager.disconnect(ws, professional_id)
    for doc in reopened:
        doc.update({"status": STATUS_OPEN, "claimed_by": None, "claimed_at": None,
                    **_ladder_start(now, doc.get("priority", "high"))})
        await manager.notify_professionals({"type": "escalation", "item": _clean(doc)})


# --- a claimed chat whose counsellor has gone ---------------------------------
async def note_member_waiting(session_id: str) -> bool:
    """The member wrote in a chat a counsellor holds. Remember since when they are waiting
    for a reply. True the first time (so the caller alerts the counsellor once)."""
    res = await get_collection("escalations").update_one(
        {"session_id": session_id, "status": STATUS_CLAIMED, "member_waiting_since": None},
        {"$set": {"member_waiting_since": datetime.utcnow()}})
    return res.modified_count > 0


async def clear_member_waiting(session_id: str) -> None:
    """The counsellor replied: the member is no longer waiting."""
    await get_collection("escalations").update_one(
        {"session_id": session_id, "status": STATUS_CLAIMED, "member_waiting_since": {"$ne": None}},
        {"$set": {"member_waiting_since": None}})


async def _reopen(doc: dict, why: str) -> bool:
    """Put one claimed item back on the open queue with a fresh ladder and give the chat back
    to Aria. False if someone changed it first."""
    now, pro = datetime.utcnow(), doc.get("claimed_by")
    fresh = {"status": STATUS_OPEN, "claimed_by": None, "claimed_at": None, "member_waiting_since": None,
             "reopened_at": now, "reopened_reason": why, **_ladder_start(now, doc.get("priority", "high"))}
    res = await get_collection("escalations").update_one(
        {"_id": doc["_id"], "status": STATUS_CLAIMED, "claimed_by": pro}, {"$set": fresh})
    if not res.modified_count:
        return False
    if await _release_session(doc["session_id"], pro):
        await manager.send_personal_message(
            {"type": "control", "human_controlled": False, "session_id": doc["session_id"]}, doc["user_id"])
    await manager.notify_professionals({"type": "escalation", "item": _clean({**doc, **fresh})})
    _kick_ladder(str(doc["_id"]))
    return True


async def reopen_claim(session_id: str, why: str) -> bool:
    """Reopen the session's claimed item now (the member is in danger and the claimer is offline)."""
    doc = await get_collection("escalations").find_one({"session_id": session_id, "status": STATUS_CLAIMED})
    return bool(doc) and await _reopen(doc, why)


async def reopen_abandoned(now: Optional[datetime] = None) -> int:
    """Reopen claimed items whose member has waited HANDOFF_CLAIM_IDLE_S for a reply while the
    counsellor is not connected. A connected counsellor is left alone (they may be on a call)."""
    from app.config import settings
    cutoff = (now or datetime.utcnow()) - timedelta(seconds=settings.HANDOFF_CLAIM_IDLE_S)
    docs = await get_collection("escalations").find(
        {"status": STATUS_CLAIMED, "member_waiting_since": {"$ne": None, "$lte": cutoff}}).to_list(length=200)
    n = 0
    for doc in docs:
        if doc.get("claimed_by") in manager.active_connections:
            continue
        n += await _reopen(doc, "counsellor not connected while the member waited")
    return n


async def handoff_lapsed(session_id: str) -> bool:
    """True if the session's latest alert ended with no human (expired unanswered, or dismissed).
    Such a chat has NOT reached a person, so the next message must be able to raise a new alert."""
    last = await get_collection("escalations").find_one(
        {"session_id": session_id}, {"status": 1}, sort=[("created_at", -1), ("_id", -1)])
    return bool(last) and last.get("status") in (STATUS_EXPIRED, STATUS_DISMISSED)


async def is_session_claimed_by(professional_id: str, session_id: str) -> bool:
    """True if this professional has claimed an active escalation for the session."""
    doc = await get_collection("escalations").find_one(
        {"session_id": session_id, "status": STATUS_CLAIMED, "claimed_by": professional_id}
    )
    return doc is not None


async def is_user_claimed_by(professional_id: str, user_id: str) -> bool:
    """True if this professional has claimed an active escalation for the user."""
    doc = await get_collection("escalations").find_one(
        {"user_id": user_id, "status": STATUS_CLAIMED, "claimed_by": professional_id}
    )
    return doc is not None


async def escalated_user_ids(professional_id: str) -> List[str]:
    """User ids escalated to this professional's view: open (anyone may claim) or
    claimed by them — not members another clinician is already handling."""
    cursor = get_collection("escalations").find({"$or": [
        {"status": STATUS_OPEN},
        {"status": STATUS_CLAIMED, "claimed_by": professional_id},
    ]})
    return list({x["user_id"] for x in await cursor.to_list(length=500)})


async def brief_escalation(esc_id: str, user_id: str, session_id: str, why: str) -> None:
    """Attach the clinician-facing referral brief, then re-push the item to the queue."""
    from app.services.referral import attach_brief  # lazy: referral imports chat services
    item = await attach_brief("escalations", esc_id, user_id, session_id, why)
    if item:
        await manager.notify_professionals({"type": "escalation", "item": item})
