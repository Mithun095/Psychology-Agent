"""
Appointments API.

Members book a session with a verified clinician; the clinician confirms or
declines. Both sides see their list. Lightweight scheduling for the demo.
"""

from datetime import datetime
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.api.deps import get_current_user, require_verified_professional
from app.models.appointment import STATUS_CONFIRMED, STATUS_DECLINED
from app.services import appointments as svc

router = APIRouter()


class BookRequest(BaseModel):
    professional_id: str
    preferred_date: datetime
    note: str = Field(default="", max_length=500)


@router.get("/clinicians")
async def clinicians(_user: dict = Depends(get_current_user)):
    """List verified clinicians a member can book."""
    return await svc.list_clinicians()


@router.post("/")
async def book(payload: BookRequest, current_user: dict = Depends(get_current_user)):
    """Request a session with a verified clinician."""
    return await svc.book(current_user["id"], payload.professional_id, payload.preferred_date, payload.note)


@router.get("/")
async def my_appointments(current_user: dict = Depends(get_current_user)):
    """The current member's booked sessions."""
    return await svc.list_for_member(current_user["id"])


@router.get("/incoming")
async def incoming(pro: dict = Depends(require_verified_professional)):
    """Requests addressed to the current clinician."""
    return await svc.list_for_professional(pro["id"])


@router.post("/{appointment_id}/confirm")
async def confirm(appointment_id: str, pro: dict = Depends(require_verified_professional)):
    """Clinician confirms a request."""
    return await svc.decide(appointment_id, pro["id"], STATUS_CONFIRMED)


@router.post("/{appointment_id}/decline")
async def decline(appointment_id: str, pro: dict = Depends(require_verified_professional)):
    """Clinician declines a request."""
    return await svc.decide(appointment_id, pro["id"], STATUS_DECLINED)


@router.post("/{appointment_id}/cancel")
async def cancel(appointment_id: str, current_user: dict = Depends(get_current_user)):
    """Member cancels their own request."""
    return await svc.cancel(appointment_id, current_user["id"])
