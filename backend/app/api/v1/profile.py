"""
Profile Card API.

A user's rolling Profile Card — what they're going through, mood/risk trend, issue
categories, key facts. It is **private by default**; only the user can read it here.
Professional/shared access is consent-gated and lives in the professionals API.
"""

from fastapi import APIRouter, Depends

from app.api.deps import get_current_user
from app.services.profile import get_or_create_profile

router = APIRouter()


@router.get("/me")
async def get_my_profile_card(current_user: dict = Depends(get_current_user)):
    """Return the current user's own Profile Card (creates an empty one if needed)."""
    return await get_or_create_profile(current_user["id"])
