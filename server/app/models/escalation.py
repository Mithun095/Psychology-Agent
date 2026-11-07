"""
Escalation queue model.

When triage decides `immediate_human`, the session is pushed onto an escalation
queue. A verified professional claims it (taking over the live session) and later
closes it (handing control back to the bot).
"""

from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field
from bson import ObjectId

from app.models.user import PyObjectId

STATUS_OPEN = "open"
STATUS_CLAIMED = "claimed"
STATUS_CLOSED = "closed"
STATUS_EXPIRED = "expired"      # high item unacked/unclaimed past the ladder's expiry: a missed handoff
STATUS_DISMISSED = "dismissed"  # an admin closed an unclaimed item (duplicate, test)
PRIORITY_ORDER = ["low", "medium", "high"]


class EscalationModel(BaseModel):
    """An item on the professional escalation queue (collection: `escalations`)."""

    id: Optional[PyObjectId] = Field(default_factory=PyObjectId, alias="_id")
    session_id: str
    user_id: str
    reason: str = "immediate_human"
    status: str = STATUS_OPEN                 # open | claimed | closed
    # low: first mention of suicidal thoughts (watch) · medium: second · high: escalate
    priority: str = "high"
    mention_count: int = 0
    brief: str = ""                           # clinician-facing referral summary (markdown)

    claimed_by: Optional[str] = None          # professional user_id
    claimed_at: Optional[datetime] = None
    closed_at: Optional[datetime] = None

    # Acknowledgement ladder (app/services/handoff_ladder.py): "ack" = "I'm on it".
    acked_at: Optional[datetime] = None
    acked_by: Optional[str] = None
    first_acked_at: Optional[datetime] = None      # first ack ever (metrics), kept when an abandoned ack is cleared
    ladder_step: int = 0
    ladder_started_at: Optional[datetime] = None   # reset when priority is raised
    next_alert_at: Optional[datetime] = None       # when the sweeper fires the next step
    alerts: List[dict] = Field(default_factory=list)  # {at, step, channel, recipient_id, ok, error}
    fallback_shown_at: Optional[datetime] = None   # member routed to a helpline
    sla_breached: bool = False
    dismissed_by: Optional[str] = None
    dismiss_reason: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)

    class Config:
        populate_by_name = True
        arbitrary_types_allowed = True
        json_encoders = {ObjectId: str}
