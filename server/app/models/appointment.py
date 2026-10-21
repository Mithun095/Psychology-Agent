"""
Appointment model — a member requests a session with a verified clinician, who
confirms or declines. Lightweight scheduling for the demo (no calendar sync).
"""

from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field
from bson import ObjectId

from app.models.user import PyObjectId

STATUS_REQUESTED = "requested"
STATUS_CONFIRMED = "confirmed"
STATUS_DECLINED = "declined"
STATUS_CANCELLED = "cancelled"


class AppointmentModel(BaseModel):
    """A scheduling request (collection: `appointments`)."""

    id: Optional[PyObjectId] = Field(default_factory=PyObjectId, alias="_id")
    user_id: str
    professional_id: str
    preferred_date: datetime
    note: str = ""
    session_id: Optional[str] = None          # the chat they booked from (for the brief)
    brief: str = ""                           # clinician-facing referral summary (markdown)
    status: str = STATUS_REQUESTED
    created_at: datetime = Field(default_factory=datetime.utcnow)
    decided_at: Optional[datetime] = None

    class Config:
        populate_by_name = True
        arbitrary_types_allowed = True
        json_encoders = {ObjectId: str}
