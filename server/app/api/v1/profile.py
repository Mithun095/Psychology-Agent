"""
Profile Card + mood journal API.

A user's rolling Profile Card — what they're going through, mood/risk trend, issue
categories, key facts — plus their self-logged mood journal. All private by default;
only the user reads it here. Professional/shared access is consent-gated elsewhere.
"""

from typing import Annotated, List
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, StringConstraints

from app.api.deps import get_current_user
from app.services.profile import get_or_create_profile, set_region
from app.services.brain import SELECTABLE_REGIONS, default_region
from app.services.mood import log_mood, list_moods

router = APIRouter()


class MoodCheckin(BaseModel):
    mood: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)] = Field(
        ..., description="A mood label, e.g. anxious, hopeful, overwhelmed")
    note: str = Field(default="", max_length=500)


class RegionUpdate(BaseModel):
    region: str = Field(..., description="Crisis-resource region key, e.g. india, us, uk, canada, australia, international")


@router.get("/me")
async def get_my_profile_card(current_user: dict = Depends(get_current_user)):
    """Return the current user's own Profile Card (creates an empty one if needed)."""
    return await get_or_create_profile(current_user["id"])


@router.get("/regions")
async def list_regions():
    """Selectable crisis-resource regions + the server default (for the picker)."""
    return {"regions": SELECTABLE_REGIONS, "default": default_region()}


@router.put("/me/region")
async def update_my_region(payload: RegionUpdate, current_user: dict = Depends(get_current_user)):
    """Set which region's crisis hotlines this user is shown (user override)."""
    return await set_region(current_user["id"], payload.region)


@router.post("/mood")
async def add_mood_checkin(payload: MoodCheckin, current_user: dict = Depends(get_current_user)):
    """Log a self-reported mood check-in."""
    return await log_mood(current_user["id"], payload.mood, payload.note)


@router.get("/mood")
async def get_mood_journal(current_user: dict = Depends(get_current_user)):
    """Return the user's recent mood check-ins (newest first)."""
    return await list_moods(current_user["id"])
