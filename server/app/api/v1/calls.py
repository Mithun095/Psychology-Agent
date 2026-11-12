"""Voice call signaling (member ↔ the counsellor holding the chat) and care notes."""

import json
from typing import Literal, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, field_validator

from app.api.deps import get_current_user, require_verified_professional
from app.services import calls as calls_svc

router = APIRouter()


class SignalRequest(BaseModel):
    kind: Literal[calls_svc.SIGNAL_KINDS]  # type: ignore[valid-type]
    data: Optional[dict] = None

    @field_validator("data")
    @classmethod
    def _bounded(cls, v):
        # An SDP is a few KB; anything far bigger is not a call signal.
        if v is not None and len(json.dumps(v)) > 20_000:
            raise ValueError("signal payload too large")
        return v


class CareNoteRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=4000)


# No rate limiter on purpose: one call setup sends a burst of ~10-20 ICE candidates, and
# only the two parties of a claimed session can reach the relay at all.
@router.post("/{session_id}/signal")
async def signal(session_id: str, body: SignalRequest, user: dict = Depends(get_current_user)):
    return await calls_svc.relay_signal(user, session_id, body.kind, body.data)


@router.post("/{session_id}/notes")
async def care_note(session_id: str, body: CareNoteRequest, pro: dict = Depends(require_verified_professional)):
    return await calls_svc.save_care_note(pro, session_id, body.text)


@router.get("/{session_id}/notes")
async def care_notes(session_id: str, pro: dict = Depends(require_verified_professional)):
    return await calls_svc.list_care_notes(pro, session_id)
