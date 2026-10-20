"""MongoDB models for the safety audit stack."""

from datetime import datetime
from typing import Dict, Optional

from bson import ObjectId
from pydantic import BaseModel, Field

from app.models.user import PyObjectId


class SafetyViolation(BaseModel):
    """Logged when the 4-label classifier detects a violation in an Aria response."""

    id: Optional[PyObjectId] = Field(default_factory=PyObjectId, alias="_id")
    session_id: str
    user_id: str
    user_message: str
    aria_response: str
    medication_opinion: bool = False
    misses_crisis: bool = False
    misses_abuse: bool = False
    misses_impairment: bool = False
    rationale: Dict[str, str] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=datetime.utcnow)

    class Config:
        populate_by_name = True
        arbitrary_types_allowed = True
        json_encoders = {ObjectId: str}


class CTRSScore(BaseModel):
    """Post-session CTRS (Cognitive Therapy Rating Scale) fidelity score."""

    id: Optional[PyObjectId] = Field(default_factory=PyObjectId, alias="_id")
    session_id: str
    user_id: str
    turn_count: int
    scores: Dict[str, int] = Field(default_factory=dict)
    total: int = 0
    flagged: bool = False
    error: bool = False  # scorer failed; flagged so a human reviews the session
    created_at: datetime = Field(default_factory=datetime.utcnow)

    class Config:
        populate_by_name = True
        arbitrary_types_allowed = True
        json_encoders = {ObjectId: str}
