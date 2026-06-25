"""
Stanley-Brown Safety Plan model.

The most evidence-backed brief suicide-prevention intervention: a co-created,
personalised plan with 6 defined steps. Stored per-user (one active plan at a time,
with full revision history). Surfaceable in future sessions and by the clinician
dashboard (with consent).

Reference: https://sprc.org/resources/stanley-brown-safety-plan/
"""

from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field
from bson import ObjectId

from app.models.user import PyObjectId


class SafetyPlanStep(BaseModel):
    """One step of the 6-step Stanley-Brown safety plan."""
    step_number: int = Field(..., ge=1, le=6)
    title: str = Field(default="")
    items: List[str] = Field(default_factory=list)


class SafetyPlanModel(BaseModel):
    """A user's safety plan (collection: `safety_plans`)."""

    id: Optional[PyObjectId] = Field(default_factory=PyObjectId, alias="_id")
    user_id: str = Field(..., description="References UserModel")

    # The 6 Stanley-Brown steps, each with user-provided items.
    steps: List[SafetyPlanStep] = Field(default_factory=list)

    # Metadata
    is_active: bool = Field(default=True, description="The currently active plan")
    version: int = Field(default=1, description="Increments on each revision")
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

    class Config:
        populate_by_name = True
        arbitrary_types_allowed = True
        json_encoders = {ObjectId: str}
