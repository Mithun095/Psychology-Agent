"""
Professional dashboard service.

A verified professional sees two kinds of clients: those who granted consent, and
those whose sessions were escalated to them. Profile/transcript access is gated by
consent OR an active claimed escalation, and every read is logged.
"""

from datetime import datetime
from typing import List, Optional

from fastapi import HTTPException, status

from app.models.consent import SCOPE_PROFILE, SCOPE_TRANSCRIPT
from app.services import consent as consent_svc
from app.services import escalation as escalation_svc
from app.services.chat import get_session, get_session_messages, save_message
from app.services.profile import get_or_create_profile
from app.utils.database import get_collection
from app.utils.websocket import manager

from bson import ObjectId


async def _user_brief(user_id: str) -> dict:
    try:
        user = await get_collection("users").find_one({"_id": ObjectId(user_id)})
    except Exception:
        user = None
    if not user:
        return {"user_id": user_id, "display_name": "Unknown", "username": None}
    return {
        "user_id": user_id,
        "display_name": user.get("display_name") or user.get("username"),
        "username": user.get("username"),
        "is_anonymous": user.get("is_anonymous", False),
    }


async def list_clients(professional_id: str) -> List[dict]:
    """Clients visible to this professional: consented + escalated."""
    now = datetime.utcnow()

    # Consent grants to this professional.
    grants = await get_collection("consents").find(
        {"professional_id": professional_id, "revoked": False}
    ).to_list(length=500)
    scopes_by_user: dict = {}
    for g in grants:
        if g.get("expires_at") and g["expires_at"] < now:
            continue
        scopes_by_user.setdefault(g["owner_user_id"], set()).update(g.get("scope", []))

    escalated = set(await escalation_svc.escalated_user_ids(professional_id))
    user_ids = set(scopes_by_user) | escalated

    clients = []
    for uid in user_ids:
        brief = await _user_brief(uid)
        scopes = scopes_by_user.get(uid, set())
        is_escalated = uid in escalated
        claimed = await escalation_svc.is_user_claimed_by(professional_id, uid)
        brief.update({
            "escalated": is_escalated,
            "claimed_by_me": claimed,
            "profile_access": (SCOPE_PROFILE in scopes) or claimed,
            "transcript_access": (SCOPE_TRANSCRIPT in scopes) or claimed,
        })
        clients.append(brief)
    return clients


async def view_profile(professional: dict, user_id: str) -> dict:
    """View a client's Profile Card (consent OR active claimed escalation). Logged."""
    allowed = await consent_svc.has_consent(user_id, professional["id"], SCOPE_PROFILE)
    if not allowed:
        allowed = await escalation_svc.is_user_claimed_by(professional["id"], user_id)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No consent to view this client's profile",
        )
    await consent_svc.log_access(professional["id"], professional.get("role", "professional"),
                                 user_id, SCOPE_PROFILE)
    
    from app.services.screeners import list_results as list_screener_results
    from app.services.safety_plan import get_active_plan

    profile = await get_or_create_profile(user_id)
    profile["screener_history"] = await list_screener_results(user_id)
    profile["safety_plan"] = await get_active_plan(user_id)
    return profile


async def view_transcript(professional: dict, session_id: str) -> dict:
    """View a session transcript (consent OR active claimed escalation). Logged."""
    session = await get_session(session_id)
    if not session:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    owner_id = session["user_id"]

    claimed = await escalation_svc.is_session_claimed_by(professional["id"], session_id)
    if not (claimed or await consent_svc.has_consent(owner_id, professional["id"], SCOPE_TRANSCRIPT)):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="No consent to view this transcript",
        )
    await consent_svc.log_access(professional["id"], professional.get("role", "professional"),
                                 owner_id, SCOPE_TRANSCRIPT, session_id=session_id)
    messages = await get_session_messages(session_id)
    # The words behind the flag are for the clinician handling it, not for everyone with consent.
    evidence = await escalation_svc.get_evidence(session_id) if claimed else []
    return {"session_id": session_id, "user_id": owner_id, "messages": messages, "evidence": evidence}


async def list_client_sessions(professional: dict, user_id: str) -> List[dict]:
    """A consenting client's conversations (transcript scope required) — the entry point
    to view_transcript, which re-checks consent and logs each read."""
    if not await consent_svc.has_consent(user_id, professional["id"], SCOPE_TRANSCRIPT):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                            detail="No consent to view this client's conversations")
    cursor = get_collection("sessions").find(
        {"user_id": user_id, "message_count": {"$gt": 0}},
        {"session_id": 1, "created_at": 1, "message_count": 1},
    ).sort("created_at", -1).limit(20)
    return [{"session_id": s["session_id"], "created_at": s.get("created_at"),
             "message_count": s.get("message_count", 0)} for s in await cursor.to_list(length=20)]


async def send_message(professional: dict, session_id: str, content: str) -> dict:
    """Professional replies in a session they've taken over; pushes to the user live."""
    session = await get_session(session_id)
    if not session:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    if not (session.get("human_controlled") and session.get("taken_over_by") == professional["id"]):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You have not taken over this session (claim the escalation first)",
        )

    await save_message(session_id, "professional", content,
                       metadata={"professional_id": professional["id"]})
    from app.services.escalation import clear_member_waiting
    await clear_member_waiting(session_id)  # the member has their reply
    # Push live to the user if they're connected.
    await manager.send_personal_message(
        {
            "type": "professional_message",
            "sender": "professional",
            "content": content,
            "session_id": session_id,
        },
        session["user_id"],
    )
    return {"session_id": session_id, "delivered": True, "content": content}


# --- on-call availability (handoff ladder recipients) -----------------------
AVAILABILITY = ("available", "busy", "away")


async def set_availability(professional_id: str, availability: str) -> None:
    if availability not in AVAILABILITY:
        raise ValueError(f"availability must be one of {AVAILABILITY}")
    await get_collection("users").update_one(
        {"_id": ObjectId(professional_id)},
        {"$set": {"availability": availability, "availability_updated_at": datetime.utcnow()}})


_VERIFIED_PRO = {"role": "professional", "is_verified": True, "is_active": {"$ne": False}}


async def recipients(audience: str) -> List[str]:
    """Alert recipients. on_call: verified active professionals explicitly available (spec
    §5.2), plus never-set ones with the dashboard open. everyone: on-call + busy professionals
    (never set counts as busy) + active admins."""
    # A verified clinician who has never set a status but has the dashboard open right now
    # counts as on call: otherwise a freshly verified clinician watching the queue is
    # skipped and a crisis goes straight to the helpline fallback. An explicit busy/away wins.
    from app.utils.websocket import manager
    watching = []
    for pid in manager.professional_ids:
        try:
            watching.append(ObjectId(pid))
        except Exception:  # noqa: BLE001 - malformed id: ignore
            pass
    on_call = {"$or": [{**_VERIFIED_PRO, "availability": "available"},
                       {**_VERIFIED_PRO, "availability": {"$in": [None]}, "_id": {"$in": watching}}]}
    if audience == "on_call":
        query = on_call
    else:
        query = {"$or": [{**_VERIFIED_PRO, "availability": {"$in": ["available", "busy", None]}},
                         {"role": "admin", "is_active": {"$ne": False}}]}
    docs = await get_collection("users").find(query, {"_id": 1}).to_list(length=1000)
    return [str(d["_id"]) for d in docs]


async def on_call_count() -> int:
    return len(await recipients("on_call"))
