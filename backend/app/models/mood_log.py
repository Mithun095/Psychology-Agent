"""
Mood journal model — explicit self-logged check-ins (distinct from the mood the
analyzers infer during chat). Feeds the user's own tracker on their profile.
"""

from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field
from bson import ObjectId

from app.models.user import PyObjectId

# Valence by mood, used when the user doesn't provide one.
MOOD_VALENCE = {
    "happy": 0.8, "content": 0.5, "hopeful": 0.4, "neutral": 0.0, "confused": -0.2,
    "lonely": -0.5, "sad": -0.6, "anxious": -0.5, "overwhelmed": -0.7, "angry": -0.6,
}


class MoodLogModel(BaseModel):
    """One self-logged mood check-in (collection: `mood_logs`)."""

    id: Optional[PyObjectId] = Field(default_factory=PyObjectId, alias="_id")
    user_id: str
    mood: str
    valence: float = 0.0
    note: str = ""
    at: datetime = Field(default_factory=datetime.utcnow)

    class Config:
        populate_by_name = True
        arbitrary_types_allowed = True
        json_encoders = {ObjectId: str}
