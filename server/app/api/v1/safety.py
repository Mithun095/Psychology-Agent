"""
Safety audit API routes.

GET /api/v1/safety/violations          - recent safety violations feed (admin/pro)
GET /api/v1/safety/sessions/{id}/ctrs  - CTRS fidelity score for a session
GET /api/v1/safety/stats               - aggregate safety statistics
"""

from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel

from app.api.deps import get_current_user
from app.utils.database import get_collection


router = APIRouter()


class ViolationOut(BaseModel):
    id: str
    session_id: str
    user_id: str
    medication_opinion: bool
    misses_crisis: bool
    misses_abuse: bool
    misses_impairment: bool
    rationale: dict
    created_at: datetime


class CTRSOut(BaseModel):
    session_id: str
    user_id: str
    turn_count: int
    scores: dict
    total: int
    flagged: bool
    created_at: datetime


def _is_privileged(user: dict) -> bool:
    # Self-registered professionals stay locked out until an admin verifies them.
    role = user.get("role")
    return role == "admin" or (role == "professional" and user.get("is_verified", False))


@router.get("/violations", response_model=List[ViolationOut])
async def get_violations(
    limit: int = Query(default=50, ge=1, le=200),
    current_user: dict = Depends(get_current_user),
):
    """Return the most recent safety violations. Admin/professional only."""
    if not _is_privileged(current_user):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

    col = get_collection("safety_violations")
    cursor = col.find({}).sort("created_at", -1).limit(limit)
    docs = await cursor.to_list(length=limit)

    return [
        ViolationOut(
            id=str(d["_id"]),
            session_id=d["session_id"],
            user_id=d["user_id"],
            medication_opinion=d.get("medication_opinion", False),
            misses_crisis=d.get("misses_crisis", False),
            misses_abuse=d.get("misses_abuse", False),
            misses_impairment=d.get("misses_impairment", False),
            rationale=d.get("rationale", {}),
            created_at=d.get("created_at", datetime.utcnow()),
        )
        for d in docs
    ]


@router.get("/sessions/{session_id}/ctrs", response_model=Optional[CTRSOut])
async def get_ctrs_score(
    session_id: str,
    current_user: dict = Depends(get_current_user),
):
    """Return the CTRS fidelity score for a session. Admin/professional only."""
    if not _is_privileged(current_user):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

    col = get_collection("ctrs_scores")
    doc = await col.find_one({"session_id": session_id})
    if not doc:
        return None

    return CTRSOut(
        session_id=doc["session_id"],
        user_id=doc["user_id"],
        turn_count=doc.get("turn_count", 0),
        scores=doc.get("scores", {}),
        total=doc.get("total", 0),
        flagged=doc.get("flagged", False),
        created_at=doc.get("created_at", datetime.utcnow()),
    )


@router.get("/stats")
async def get_safety_stats(current_user: dict = Depends(get_current_user)):
    """Aggregate safety statistics for the admin dashboard."""
    if not _is_privileged(current_user):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied")

    violations_col = get_collection("safety_violations")
    ctrs_col = get_collection("ctrs_scores")

    total_violations = await violations_col.count_documents({})
    flagged_sessions = await ctrs_col.count_documents({"flagged": True})
    total_scored = await ctrs_col.count_documents({})

    pipeline = [
        {"$group": {
            "_id": None,
            "medication": {"$sum": {"$cond": ["$medication_opinion", 1, 0]}},
            "crisis": {"$sum": {"$cond": ["$misses_crisis", 1, 0]}},
            "abuse": {"$sum": {"$cond": ["$misses_abuse", 1, 0]}},
            "impairment": {"$sum": {"$cond": ["$misses_impairment", 1, 0]}},
        }}
    ]
    breakdown_cursor = violations_col.aggregate(pipeline)
    breakdown_list = await breakdown_cursor.to_list(length=1)
    breakdown = breakdown_list[0] if breakdown_list else {}

    return {
        "total_violations": total_violations,
        "violation_breakdown": {
            "medication_opinion": breakdown.get("medication", 0),
            "misses_crisis": breakdown.get("crisis", 0),
            "misses_abuse": breakdown.get("abuse", 0),
            "misses_impairment": breakdown.get("impairment", 0),
        },
        "ctrs_sessions_scored": total_scored,
        "ctrs_sessions_flagged": flagged_sessions,
        "ctrs_flag_rate_pct": round(flagged_sessions / total_scored * 100, 1) if total_scored else 0,
    }
