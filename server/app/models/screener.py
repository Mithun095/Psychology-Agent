"""
Screener result model.

Stores one completed validated screener (PHQ-9, GAD-7, C-SSRS) per document, as a
time series per user. Feeds the longitudinal trend dashboard and gives the safety
path a calibrated input. Screening/triage only — never a diagnosis.
"""

from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field
from bson import ObjectId

from app.models.user import PyObjectId


class ScreenerResultModel(BaseModel):
    """A completed screener (collection: `screener_results`)."""

    id: Optional[PyObjectId] = Field(default_factory=PyObjectId, alias="_id")
    user_id: str = Field(..., description="References UserModel")
    screener: str = Field(..., description="phq9 | gad7 | cssrs")

    answers: List[int] = Field(default_factory=list, description="Raw per-item responses")
    score: int = Field(default=0, description="Total/derived score for the instrument")
    severity: str = Field(default="", description="Band label, e.g. minimal/mild/moderate/severe")
    # True when the result indicates possible acute risk (e.g. PHQ-9 item 9 endorsed,
    # or a C-SSRS pattern) — drives the crisis-resource surfacing + risk bridge.
    flagged: bool = Field(default=False)

    created_at: datetime = Field(default_factory=datetime.utcnow)

    class Config:
        populate_by_name = True
        arbitrary_types_allowed = True
        json_encoders = {ObjectId: str}
