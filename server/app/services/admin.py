"""
Admin service — professional verification and admin bootstrap.

Professionals must be **admin-verified** before they gain any clinician access
(never let anyone self-claim a clinician on a health product). The first admin is
created out-of-band via a bootstrap secret, after which admins verify professionals.
"""

from datetime import datetime
from typing import List, Optional

from bson import ObjectId
from fastapi import HTTPException, status
from pymongo.errors import DuplicateKeyError

from app.models.user import UserRole
from app.utils.database import get_collection


def _public(user: dict) -> dict:
    """Strip sensitive fields from a user document for API responses."""
    return {
        "id": str(user["_id"]),
        "username": user.get("username"),
        "display_name": user.get("display_name"),
        "email": user.get("email"),
        "role": user.get("role", UserRole.USER.value),
        "is_professional": user.get("is_professional", False),
        "is_verified": user.get("is_verified", False),
        "is_active": user.get("is_active", True),
        "created_at": user.get("created_at"),
        "verification_status": ("approved" if user.get("is_verified") else user.get("verification_status") or "pending")
        if user.get("role") == UserRole.PROFESSIONAL.value else None,
        "rejection_reason": user.get("rejection_reason"),
        "applied_at": user.get("applied_at"),
    }


async def bootstrap_admin(username: str) -> dict:
    """Promote an existing user to admin (one-shot: only to seed the first admin)."""
    users = get_collection("users")

    # One-shot guard: once any admin exists, this route is permanently closed so a
    # leaked bootstrap secret can't be used to self-promote later.
    if await users.count_documents({"role": UserRole.ADMIN.value}) > 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An admin already exists; bootstrap is disabled.",
        )

    user = (await users.find_one({"username": username})
            or await users.find_one({"username": username.strip().lower()}))
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    # Persisted one-shot marker: stays closed even if every admin later deletes
    # their account, and the unique _id makes concurrent bootstraps race-safe.
    try:
        await get_collection("meta").insert_one({"_id": "admin_bootstrap", "user_id": str(user["_id"]),
                                                 "at": datetime.utcnow()})
    except DuplicateKeyError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An admin already exists; bootstrap is disabled.",
        )

    await users.update_one(
        {"_id": user["_id"]},
        {"$set": {"role": UserRole.ADMIN.value, "is_verified": True,
                  "last_active": datetime.utcnow()}},
    )
    user = await users.find_one({"_id": user["_id"]})
    return _public(user)


async def list_professionals(verified: Optional[bool] = None) -> List[dict]:
    """List professional accounts, optionally filtered by verification status."""
    users = get_collection("users")
    query: dict = {"role": UserRole.PROFESSIONAL.value}
    if verified is not None:
        query["is_verified"] = verified
    cursor = users.find(query).sort("created_at", -1)
    out = [_public(u) for u in await cursor.to_list(length=200)]
    from app.services.credentials import meta_for
    creds = await meta_for([u["id"] for u in out])
    for u in out:
        u["credential"] = creds.get(u["id"])  # what they submitted as proof (no file bytes)
    return out


async def system_metrics() -> dict:
    """Aggregate counts + LLM key-pool stats for the admin dashboard."""
    from app.services.brain import key_pool_stats

    users = get_collection("users")
    sessions = get_collection("sessions")
    escalations = get_collection("escalations")
    appointments = get_collection("appointments")

    async def n(coll, q=None):
        return await coll.count_documents(q or {})

    return {
        "users": {
            "total": await n(users),
            "members": await n(users, {"role": UserRole.USER.value}),
            "professionals": await n(users, {"role": UserRole.PROFESSIONAL.value}),
            "verified_professionals": await n(users, {"role": UserRole.PROFESSIONAL.value, "is_verified": True}),
            "admins": await n(users, {"role": UserRole.ADMIN.value}),
            "anonymous": await n(users, {"is_anonymous": True}),
        },
        "sessions": {
            "total": await n(sessions),
            "crisis_detected": await n(sessions, {"crisis_detected": True}),
            "escalated": await n(sessions, {"escalated_to_professional": True}),
        },
        "messages": await n(get_collection("messages")),
        "escalations": {
            "open": await n(escalations, {"status": "open"}),
            "claimed": await n(escalations, {"status": "claimed"}),
            "closed": await n(escalations, {"status": "closed"}),
        },
        "appointments": {
            "requested": await n(appointments, {"status": "requested"}),
            "confirmed": await n(appointments, {"status": "confirmed"}),
        },
        "llm_key_pool": key_pool_stats(),
    }


async def set_professional_verified(user_id: str, verified: bool) -> dict:
    """Verify (or un-verify) a professional account."""
    users = get_collection("users")
    try:
        oid = ObjectId(user_id)
    except Exception:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid user id")

    user = await users.find_one({"_id": oid})
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    if user.get("role") != UserRole.PROFESSIONAL.value:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="User is not a professional")

    await users.update_one({"_id": oid}, {"$set": {
        "is_verified": verified, "verification_status": "approved" if verified else "pending",
        "rejection_reason": None, "reviewed_at": datetime.utcnow()}})
    if not verified:
        from app.services.escalation import release_professional
        from app.utils.websocket import manager
        await release_professional(user_id)
        await manager.drop_user(user_id)  # stop the live escalation feed now
    user = await users.find_one({"_id": oid})
    return _public(user)


async def reject_application(user_id: str, reason: str) -> dict:
    """Decline a clinician application with a reason they'll see; they may re-submit."""
    users = get_collection("users")
    try:
        oid = ObjectId(user_id)
    except Exception:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid user id")
    user = await users.find_one({"_id": oid})
    if not user or user.get("role") != UserRole.PROFESSIONAL.value:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clinician not found")
    await users.update_one({"_id": oid}, {"$set": {
        "is_verified": False, "verification_status": "rejected",
        "rejection_reason": " ".join(reason.split())[:500], "reviewed_at": datetime.utcnow()}})
    if user.get("is_verified"):  # was live: take them off the feed now
        from app.services.escalation import release_professional
        from app.utils.websocket import manager
        await release_professional(user_id)
        await manager.drop_user(user_id)
    return _public(await users.find_one({"_id": oid}))
