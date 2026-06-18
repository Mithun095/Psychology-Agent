"""
Escalation service — the crisis handoff queue.

create → (notify professionals) → claim (professional takes over the live session,
bot steps back) → close (control returns to the bot). One open escalation per
session at a time.
"""

from datetime import datetime
from typing import List, Optional

from bson import ObjectId
from fastapi import HTTPException, status

from app.models.escalation import (
    EscalationModel,
    STATUS_OPEN,
    STATUS_CLAIMED,
    STATUS_CLOSED,
)
from app.utils.database import get_collection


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


async def create_escalation(session_id: str, user_id: str, reason: str = "immediate_human") -> Optional[dict]:
    """Queue an escalation for a session (idempotent — one open/claimed per session)."""
    escalations = get_collection("escalations")
    existing = await escalations.find_one(
        {"session_id": session_id, "status": {"$in": [STATUS_OPEN, STATUS_CLAIMED]}}
    )
    if existing:
        return _clean(existing)
    doc = EscalationModel(session_id=session_id, user_id=user_id, reason=reason)
    res = await escalations.insert_one(doc.model_dump(by_alias=True))
    return _clean(await escalations.find_one({"_id": res.inserted_id}))


async def list_escalations(status_filter: Optional[str] = None) -> List[dict]:
    """List queue items (default: open + claimed, newest first)."""
    query = {"status": status_filter} if status_filter else {"status": {"$in": [STATUS_OPEN, STATUS_CLAIMED]}}
    cursor = get_collection("escalations").find(query).sort("created_at", -1)
    return [_clean(x) for x in await cursor.to_list(length=200)]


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
    if doc["status"] == STATUS_CLOSED:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Escalation already closed")
    if doc["status"] == STATUS_CLAIMED and doc.get("claimed_by") != professional_id:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Already claimed by another professional")

    await escalations.update_one(
        {"_id": doc["_id"]},
        {"$set": {"status": STATUS_CLAIMED, "claimed_by": professional_id, "claimed_at": datetime.utcnow()}},
    )
    await _set_session_control(doc["session_id"], True, professional_id)
    return _clean(await escalations.find_one({"_id": doc["_id"]}))


async def close_escalation(escalation_id: str, professional_id: str) -> dict:
    """Close an escalation and hand control back to the bot."""
    escalations = get_collection("escalations")
    doc = await _get(escalation_id)
    if doc.get("claimed_by") not in (None, professional_id):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not your escalation")

    await escalations.update_one(
        {"_id": doc["_id"]},
        {"$set": {"status": STATUS_CLOSED, "closed_at": datetime.utcnow()}},
    )
    await _set_session_control(doc["session_id"], False, None)
    return _clean(await escalations.find_one({"_id": doc["_id"]}))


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


async def escalated_user_ids() -> List[str]:
    """User ids with an open/claimed escalation (for the professional client list)."""
    cursor = get_collection("escalations").find(
        {"status": {"$in": [STATUS_OPEN, STATUS_CLAIMED]}}
    )
    return list({x["user_id"] for x in await cursor.to_list(length=500)})
