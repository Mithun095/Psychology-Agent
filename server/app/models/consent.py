"""
Consent & access-log models.

A user's Profile Card and transcripts are **private by default**. Access by a
professional requires an explicit, revocable consent grant from the user — either
a direct grant to a specific professional, or a time-limited share token a
professional redeems into a grant. Every access is logged.
"""

from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field
from bson import ObjectId

from app.models.user import PyObjectId

# What a consent can cover.
SCOPE_PROFILE = "profile"
SCOPE_TRANSCRIPT = "transcript"
VALID_SCOPES = {SCOPE_PROFILE, SCOPE_TRANSCRIPT}


class ConsentModel(BaseModel):
    """A grant from a user to a professional (collection: `consents`)."""

    id: Optional[PyObjectId] = Field(default_factory=PyObjectId, alias="_id")
    owner_user_id: str                       # the user who owns the data
    professional_id: str                     # the professional being granted access
    scope: List[str] = Field(default_factory=lambda: [SCOPE_PROFILE])
    source: str = "direct"                    # direct | token
    revoked: bool = False
    created_at: datetime = Field(default_factory=datetime.utcnow)
    expires_at: Optional[datetime] = None     # None = no expiry

    class Config:
        populate_by_name = True
        arbitrary_types_allowed = True
        json_encoders = {ObjectId: str}


class ShareTokenModel(BaseModel):
    """A time-limited token a user mints; a professional redeems it (collection: `share_tokens`)."""

    id: Optional[PyObjectId] = Field(default_factory=PyObjectId, alias="_id")
    owner_user_id: str
    token: str
    scope: List[str] = Field(default_factory=lambda: [SCOPE_PROFILE])
    revoked: bool = False
    created_at: datetime = Field(default_factory=datetime.utcnow)
    expires_at: Optional[datetime] = None

    class Config:
        populate_by_name = True
        arbitrary_types_allowed = True
        json_encoders = {ObjectId: str}


class AccessLogModel(BaseModel):
    """An audit record of a professional/admin reading user data (collection: `access_logs`)."""

    id: Optional[PyObjectId] = Field(default_factory=PyObjectId, alias="_id")
    accessor_id: str
    accessor_role: str
    owner_user_id: str
    resource: str                             # profile | transcript
    session_id: Optional[str] = None
    at: datetime = Field(default_factory=datetime.utcnow)

    class Config:
        populate_by_name = True
        arbitrary_types_allowed = True
        json_encoders = {ObjectId: str}

class ModelAuditLogModel(BaseModel):
    """An audit record of an LLM decision or data generation (collection: `audit_logs`)."""

    id: Optional[PyObjectId] = Field(default_factory=PyObjectId, alias="_id")
    request_id: str
    user_id: Optional[str] = None
    session_id: Optional[str] = None
    agent: str
    model: str
    sanitized_input: str
    sanitized_output: str
    decision_metadata: dict = Field(default_factory=dict)
    at: datetime = Field(default_factory=datetime.utcnow)

    class Config:
        populate_by_name = True
        arbitrary_types_allowed = True
        json_encoders = {ObjectId: str}
