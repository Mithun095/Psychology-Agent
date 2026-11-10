"""
Profile Card Database Model

A rolling, private profile per user: what they're going through, mood/risk trend,
and issue categories. Maintained by the Profile Updater agent + deterministic
signal merges. Sharing is consent-gated (see the consent model/service).
"""

from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field
from bson import ObjectId

from app.models.user import PyObjectId


class MoodPoint(BaseModel):
    """One mood reading on the trend line."""
    mood: str
    valence: float = 0.0
    at: datetime = Field(default_factory=datetime.utcnow)


class ProfileModel(BaseModel):
    """User Profile Card document (collection: `profiles`, keyed by user_id)."""

    id: Optional[PyObjectId] = Field(default_factory=PyObjectId, alias="_id")
    user_id: str = Field(..., description="References UserModel (unique)")

    rolling_summary: str = ""
    current_risk: str = "none"                    # none | low | medium | high | critical
    mood_trend: List[MoodPoint] = Field(default_factory=list)   # most recent last (capped)
    issue_categories: List[str] = Field(default_factory=list)   # deduped triage themes
    key_facts: List[str] = Field(default_factory=list)
    # Typed (subject, relation, object) facts with supersession — see brain/core/profile.py:merge_facts.
    facts: List[Dict[str, Any]] = Field(default_factory=list)
    # Crisis-resource region (hotline routing). None -> server default; user-overridable.
    region: Optional[str] = None

    turn_count: int = 0
    # Timestamps of active suicidal-ideation turns (capped) — graduated escalation.
    risk_mentions: List[datetime] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    narrative_updated_at: Optional[datetime] = None  # last LLM refresh of summary/key facts

    class Config:
        populate_by_name = True
        arbitrary_types_allowed = True
        json_encoders = {ObjectId: str}
