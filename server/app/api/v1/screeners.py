"""
Evidence-based screener API (PHQ-9, GAD-7, C-SSRS).

Validated questionnaires scored to standard cut-offs — screening/triage aids, not a
diagnosis. A flagged result (e.g. PHQ-9 item 9) returns region-aware crisis resources
inline so the UI can surface help immediately.
"""

from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.api.deps import get_current_user
from app.services.screeners import SCREENERS, list_screeners, submit_screener, list_results

router = APIRouter()


class ScreenerSubmission(BaseModel):
    answers: List[int] = Field(..., description="One integer response per item, in order")


@router.get("")
async def get_screeners():
    """Definitions for every available screener (for rendering the form)."""
    return {"screeners": list_screeners()}


@router.get("/results")
async def get_results(
    screener: Optional[str] = None,
    current_user: dict = Depends(get_current_user),
):
    """The current user's screener history (newest first)."""
    results = await list_results(current_user["id"], screener)
    # Stored results keep only the score: add the scale's title and maximum, so history
    # reads "PHQ-9 · 4 of 27" instead of "PHQ9 · 4" (and trend charts have a scale).
    for r in results:
        d = SCREENERS.get(r.get("screener"), {})
        r.setdefault("title", d.get("title"))
        r.setdefault("max_score", d.get("max_score"))
    return {"results": results}


@router.post("/{screener_id}/submit")
async def post_submission(
    screener_id: str,
    payload: ScreenerSubmission,
    current_user: dict = Depends(get_current_user),
):
    """Score + store a completed screener; returns the score, severity, supportive
    interpretation, and (when flagged) region-aware crisis resources."""
    try:
        return await submit_screener(current_user["id"], screener_id, payload.answers)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
