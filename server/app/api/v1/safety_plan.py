"""
Stanley-Brown Safety Plan API.

Co-create a personalised 6-step safety plan (warning signs → internal coping →
social distractions → people for help → professionals/crisis lines →
making the environment safe). Versioned per-user with full history.

Reference: https://sprc.org/resources/stanley-brown-safety-plan/
"""

from typing import Annotated, List, Dict
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field, StringConstraints, field_validator

from app.api.deps import get_current_user
from app.services.safety_plan import (
    get_plan_template,
    get_active_plan,
    get_plan_history,
    save_plan,
    delete_plan,
)

router = APIRouter()


class PlanStepPayload(BaseModel):
    step_number: int = Field(..., ge=1, le=6)
    # Generous storage bounds only (the UI sets none): a 422 must never stop a member
    # saving their safety plan. The 1 MB body cap is the abuse limit.
    title: str = Field(default="", max_length=500)
    items: List[Annotated[str, StringConstraints(max_length=2000)]] = Field(default_factory=list, max_length=50)


class SavePlanPayload(BaseModel):
    steps: List[PlanStepPayload] = Field(..., min_length=1, max_length=6)

    @field_validator("steps")
    @classmethod
    def _unique_steps(cls, v):
        if len({s.step_number for s in v}) != len(v):
            raise ValueError("each step_number may appear only once")
        return v


@router.get("/template")
async def get_template():
    """The 6-step template with prompts and examples for the builder UI."""
    return {"steps": get_plan_template()}


@router.get("")
async def get_plan(current_user: dict = Depends(get_current_user)):
    """The user's active safety plan (or null)."""
    plan = await get_active_plan(current_user["id"])
    return {"plan": plan}


@router.get("/history")
async def get_history(current_user: dict = Depends(get_current_user)):
    """All versions of the user's safety plan (newest first)."""
    plans = await get_plan_history(current_user["id"])
    return {"plans": plans}


@router.post("")
async def create_or_update_plan(
    payload: SavePlanPayload,
    current_user: dict = Depends(get_current_user),
):
    """Save or update the safety plan. Creates a new version if one already exists."""
    steps = [s.model_dump() for s in payload.steps]
    plan = await save_plan(current_user["id"], steps)
    return {"plan": plan}


@router.delete("")
async def deactivate_plan(current_user: dict = Depends(get_current_user)):
    """Deactivate the active safety plan (soft delete — history is preserved)."""
    deleted = await delete_plan(current_user["id"])
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No active safety plan found")
    return {"deleted": True}
