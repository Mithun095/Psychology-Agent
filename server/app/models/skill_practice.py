"""
DBT skill-practice log.

Records when a user completes an interactive DBT skill exercise
(server/brain/prompts/dbt_skills.py), with an optional post-practice
effectiveness rating. Same shape/intent as MoodLog and ScreenerResult.
"""

from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field
from bson import ObjectId

from app.models.user import PyObjectId


class SkillPracticeModel(BaseModel):
    """One completed DBT skill practice (collection: `skill_practices`)."""

    id: Optional[PyObjectId] = Field(default_factory=PyObjectId, alias="_id")
    user_id: str
    module_id: str
    skill_id: str
    rating: Optional[int] = Field(default=None, ge=1, le=5, description="Optional 1-5 'did this help?' rating")
    # Agent message whose suggested_skill led here; None = picked from the library.
    message_id: Optional[str] = None
    completed_at: datetime = Field(default_factory=datetime.utcnow)

    class Config:
        populate_by_name = True
        arbitrary_types_allowed = True
        json_encoders = {ObjectId: str}
