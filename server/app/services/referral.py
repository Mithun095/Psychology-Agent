"""
Referral briefs for clinicians: when a member books a consultation or is escalated,
write a short summary (history, today's conversation, why, risk) onto the appointment
or escalation so the doctor understands the situation before they step in.
"""

from typing import Optional

from bson import ObjectId

from app.services.brain import _profile_context, risk_mention_window_days
from app.services.chat import get_session, get_session_messages
from app.services.profile import get_profile, recent_risk_mentions
from app.utils.database import get_collection
from core.referral import write_brief  # brain/ is on sys.path via app.services.brain


async def build_brief(user_id: str, session_id: Optional[str], reason: str) -> str:
    """Compose the brief from the member's Profile Card and (their own) chat session."""
    profile = await get_profile(user_id)
    transcript, latest_risk = [], None
    session = await get_session(session_id) if session_id else None
    if session and session.get("user_id") == user_id:  # never summarise someone else's chat
        for m in await get_session_messages(session_id, limit=40):
            transcript.append((m.get("sender_type", ""), m.get("content", "")))
            meta = m.get("metadata") or {}
            if m.get("sender_type") == "agent" and meta.get("crisis_level"):
                latest_risk = meta
    days = risk_mention_window_days()
    mentions = recent_risk_mentions(profile, days)
    risk = f"current risk level: {(latest_risk or {}).get('crisis_level') or (profile or {}).get('current_risk', 'none')}"
    if mentions:
        risk += f"; suicidal thoughts mentioned {mentions} time(s) in the last {days} days"
    if latest_risk and latest_risk.get("triage_rationale"):
        risk += f"; triage note: {latest_risk['triage_rationale']}"
    # The Profile Card is built from chat turns, so for a brand-new member it only echoes
    # THIS conversation — passing it as "history" made the brief invent a past pattern.
    has_past = await get_collection("sessions").find_one(
        {"user_id": user_id, "session_id": {"$ne": session_id}, "message_count": {"$gt": 0}})
    background = _profile_context(profile) if has_past else ""
    return await write_brief(background, transcript, reason, risk)


async def attach_brief(collection: str, doc_id: str, user_id: str, session_id: Optional[str], reason: str) -> Optional[dict]:
    """Write a brief onto an appointment/escalation document; returns the updated doc."""
    brief = await build_brief(user_id, session_id, reason)
    col = get_collection(collection)
    await col.update_one({"_id": ObjectId(doc_id)}, {"$set": {"brief": brief}})
    doc = await col.find_one({"_id": ObjectId(doc_id)})
    if doc:
        doc["id"] = str(doc.pop("_id"))
    return doc
