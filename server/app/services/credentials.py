"""
Clinician credentials: the proof a psychologist uploads when applying (certificate or
licence document + qualification + registration number), reviewed by an admin.

Files live in MongoDB (one document per applicant, replaced on re-upload) because the
API host's disk is ephemeral. Only PDF / PNG / JPEG are accepted, checked by their bytes,
and they are only ever served back to admins with a sandboxed, no-sniff response.
"""

from datetime import datetime
from typing import Optional

from bson import Binary, ObjectId
from fastapi import HTTPException, status

from app.utils.database import get_collection

MAX_BYTES = 5 * 1024 * 1024
_SIGNATURES = (
    (b"%PDF-", "application/pdf"),
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"\xff\xd8\xff", "image/jpeg"),
)

# A professional's application state (users.verification_status). is_verified stays the gate.
PENDING, APPROVED, REJECTED = "pending", "approved", "rejected"


def sniff(data: bytes) -> Optional[str]:
    """The real content type from the file's first bytes, or None if not an allowed type."""
    for sig, ctype in _SIGNATURES:
        if data.startswith(sig):
            return ctype
    return None


def _meta(doc: Optional[dict]) -> Optional[dict]:
    if not doc:
        return None
    return {"filename": doc.get("filename"), "content_type": doc.get("content_type"),
            "size": doc.get("size"), "qualification": doc.get("qualification"),
            "license_number": doc.get("license_number"), "uploaded_at": doc.get("uploaded_at")}


async def save(user_id: str, filename: str, data: bytes, qualification: str, license_number: str) -> dict:
    qualification = " ".join((qualification or "").split())
    license_number = " ".join((license_number or "").split())
    if not 2 <= len(qualification) <= 200:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                            detail="Please enter your qualification (for example, M.Phil Clinical Psychology).")
    if not 2 <= len(license_number) <= 100:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                            detail="Please enter your registration or licence number.")
    if not data:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Please attach your certificate.")
    if len(data) > MAX_BYTES:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                            detail="That file is over 5 MB. Please upload a smaller scan or photo.")
    ctype = sniff(data)
    if not ctype:
        raise HTTPException(status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                            detail="Please upload a PDF, PNG or JPG of your certificate.")
    safe_name = "".join(ch for ch in (filename or "certificate") if ch.isalnum() or ch in "._- ")[:100] or "certificate"
    now = datetime.utcnow()
    await get_collection("credentials").update_one(
        {"user_id": user_id},
        {"$set": {"user_id": user_id, "filename": safe_name, "content_type": ctype, "size": len(data),
                  "data": Binary(data), "qualification": qualification,
                  "license_number": license_number, "uploaded_at": now}},
        upsert=True,
    )
    # A (re-)submission puts the application back in the review queue.
    await get_collection("users").update_one(
        {"_id": ObjectId(user_id), "is_verified": {"$ne": True}},
        {"$set": {"verification_status": PENDING, "rejection_reason": None, "applied_at": now}},
    )
    return await mine(user_id)


async def mine(user_id: str) -> dict:
    """The applicant's own view: their submission (no file bytes) and review status."""
    user = await get_collection("users").find_one({"_id": ObjectId(user_id)},
                                                   {"is_verified": 1, "verification_status": 1, "rejection_reason": 1})
    doc = await get_collection("credentials").find_one({"user_id": user_id}, {"data": 0})
    state = APPROVED if (user or {}).get("is_verified") else ((user or {}).get("verification_status") or PENDING)
    return {"status": state, "rejection_reason": (user or {}).get("rejection_reason"), "credential": _meta(doc)}


async def meta_for(user_ids: list) -> dict:
    """{user_id: credential metadata} for the admin's clinician list (no file bytes)."""
    docs = await get_collection("credentials").find({"user_id": {"$in": user_ids}}, {"data": 0}).to_list(length=500)
    return {d["user_id"]: _meta(d) for d in docs}


async def file_for_admin(user_id: str) -> dict:
    doc = await get_collection("credentials").find_one({"user_id": user_id})
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No certificate uploaded")
    return {"data": bytes(doc["data"]), "content_type": doc["content_type"], "filename": doc.get("filename", "certificate")}
