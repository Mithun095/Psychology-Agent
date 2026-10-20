"""
DBT Skills Coach API.

Serves the static skill catalogue and logs/reads a user's practice history.
Mirrors the Safety Plan router pattern (app/api/v1/safety_plan.py).
"""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.api.deps import get_current_user
from app.services.skills import get_modules, is_valid_skill, log_practice, get_practice_history

router = APIRouter()


class LogPracticePayload(BaseModel):
    module_id: str
    skill_id: str
    rating: Optional[int] = Field(default=None, ge=1, le=5)
    message_id: Optional[str] = Field(default=None, max_length=64, description="Agent message that suggested this skill, if any")


@router.get("/modules")
async def list_modules():
    """The full DBT skill catalogue (modules -> skills -> steps) for the library page."""
    return {"modules": get_modules()}


@router.post("/practice")
async def practice(payload: LogPracticePayload, current_user: dict = Depends(get_current_user)):
    """Log a completed skill practice, with an optional 1-5 effectiveness rating."""
    if not is_valid_skill(payload.module_id, payload.skill_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Unknown module_id/skill_id")
    return await log_practice(current_user["id"], payload.module_id, payload.skill_id, payload.rating, payload.message_id)


@router.get("/history")
async def history(current_user: dict = Depends(get_current_user)):
    """The user's practice log, newest first."""
    return {"practices": await get_practice_history(current_user["id"])}
