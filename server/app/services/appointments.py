"""Appointments service — book sessions with verified clinicians; confirm/decline."""

from datetime import datetime
from typing import List, Optional

from bson import ObjectId
from fastapi import HTTPException, status

from app.models.appointment import (
    AppointmentModel,
    STATUS_REQUESTED, STATUS_CONFIRMED, STATUS_DECLINED, STATUS_CANCELLED,
)
from app.models.user import UserRole
from app.utils.database import get_collection


def _clean(doc: dict) -> dict:
    doc = dict(doc)
    if "_id" in doc:
        doc["id"] = str(doc.pop("_id"))
    return doc


async def _enrich(appts: List[dict]) -> List[dict]:
    """Attach clinician/member display names for friendlier UIs."""
    users = get_collection("users")
    ids = {a["user_id"] for a in appts} | {a["professional_id"] for a in appts}
    names: dict = {}
    for uid in ids:
        try:
            u = await users.find_one({"_id": ObjectId(uid)})
            if u:
                names[uid] = u.get("display_name") or u.get("username")
        except Exception:
            pass
    for a in appts:
        a["member_name"] = names.get(a["user_id"], "Member")
        a["clinician_name"] = names.get(a["professional_id"], "Clinician")
    return appts


async def list_clinicians() -> List[dict]:
    """Verified clinicians a member can book (public-safe brief)."""
    cursor = get_collection("users").find(
        {"role": UserRole.PROFESSIONAL.value, "is_verified": True}
    ).sort("created_at", -1)
    return [
        {"id": str(u["_id"]), "display_name": u.get("display_name") or u.get("username"), "username": u.get("username")}
        for u in await cursor.to_list(length=200)
    ]


async def book(user_id: str, professional_id: str, preferred_date: datetime, note: str = "",
               session_id: Optional[str] = None) -> dict:
    users = get_collection("users")
    try:
        prof = await users.find_one({"_id": ObjectId(professional_id)})
    except Exception:
        prof = None
    if not prof or prof.get("role") != UserRole.PROFESSIONAL.value or not prof.get("is_verified"):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clinician not found or not verified")

    # Only link the member's OWN conversation (don't store another user's session id).
    if session_id and not await get_collection("sessions").find_one({"session_id": session_id, "user_id": user_id}):
        session_id = None
    appts = get_collection("appointments")
    appt = AppointmentModel(user_id=user_id, professional_id=professional_id, preferred_date=preferred_date,
                            note=note.strip()[:500], session_id=session_id)
    res = await appts.insert_one(appt.model_dump(by_alias=True))

    # The doctor's summary takes an LLM round-trip; write it in the background so the
    # booking confirms instantly (the clinician's list shows it once ready).
    from app.services.referral import attach_brief
    from core.background import spawn
    reason = "The member asked to book a session with a consultant."
    if note.strip():
        reason += f' Their note: "{note.strip()[:300]}"'
    async def _brief_then_notify():
        await attach_brief("appointments", str(res.inserted_id), user_id, session_id, reason)
        await _notify_clinician(professional_id)  # the brief is now on it

    spawn(_brief_then_notify(), "referral brief")
    await _notify_clinician(professional_id)  # the request itself, straight away
    return (await _enrich([_clean(await appts.find_one({"_id": res.inserted_id}))]))[0]


async def _notify_clinician(professional_id: str) -> None:
    """Tell the clinician's open dashboard their sessions list changed (best-effort)."""
    try:
        from app.utils.websocket import manager
        await manager.send_personal_message({"type": "appointments_changed"}, professional_id)
    except Exception:  # noqa: BLE001 - live refresh is a nicety; the list loads on reload anyway
        pass


async def list_for_member(user_id: str) -> List[dict]:
    cursor = get_collection("appointments").find({"user_id": user_id}).sort("preferred_date", -1)
    # The referral brief is written for the clinician; members see their own chat instead.
    return await _enrich([{k: v for k, v in _clean(a).items() if k != "brief"}
                          for a in await cursor.to_list(length=200)])


async def list_for_professional(professional_id: str) -> List[dict]:
    cursor = get_collection("appointments").find({"professional_id": professional_id}).sort("preferred_date", -1)
    return await _enrich([_clean(a) for a in await cursor.to_list(length=200)])


async def _get(appt_id: str) -> dict:
    try:
        oid = ObjectId(appt_id)
    except Exception:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid appointment id")
    doc = await get_collection("appointments").find_one({"_id": oid})
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Appointment not found")
    return doc


async def get_appointment(appt_id: str, user_id: str) -> dict:
    """Fetch an appointment if the user is authorized to view it."""
    doc = await _get(appt_id)
    if doc["user_id"] != user_id and doc["professional_id"] != user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not your appointment")
    return (await _enrich([_clean(doc)]))[0]


async def decide(appt_id: str, professional_id: str, new_status: str) -> dict:
    """Clinician confirms or declines a request for themselves."""
    if new_status not in (STATUS_CONFIRMED, STATUS_DECLINED):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid decision")
    doc = await _get(appt_id)
    if doc["professional_id"] != professional_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not your appointment")
    appts = get_collection("appointments")
    # Only a pending request can be decided (never resurrect a cancelled one).
    res = await appts.update_one(
        {"_id": doc["_id"], "status": STATUS_REQUESTED},
        {"$set": {"status": new_status, "decided_at": datetime.utcnow()}},
    )
    if not res.matched_count:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Appointment is already {doc['status']}")
    await _notify_clinician(doc["professional_id"])
    # Member-facing: the referral brief is written for the clinician, never returned here.
    out = _clean(await appts.find_one({"_id": doc["_id"]}))
    out.pop("brief", None)
    return (await _enrich([out]))[0]


async def cancel(appt_id: str, user_id: str) -> dict:
    """Member cancels their own request."""
    doc = await _get(appt_id)
    if doc["user_id"] != user_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not your appointment")
    appts = get_collection("appointments")
    # Only an open appointment can be cancelled (not a declined/already-cancelled one).
    res = await appts.update_one(
        {"_id": doc["_id"], "status": {"$in": [STATUS_REQUESTED, STATUS_CONFIRMED]}},
        {"$set": {"status": STATUS_CANCELLED, "decided_at": datetime.utcnow()}},
    )
    if not res.matched_count:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Appointment is already {doc['status']}")
    await _notify_clinician(doc["professional_id"])
    # Member-facing: the referral brief is written for the clinician, never returned here.
    out = _clean(await appts.find_one({"_id": doc["_id"]}))
    out.pop("brief", None)
    return (await _enrich([out]))[0]
