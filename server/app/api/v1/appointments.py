"""
Appointments API.

Members book a session with a verified clinician; the clinician confirms or
declines. Both sides see their list. Lightweight scheduling for the demo.
"""

from datetime import datetime, timezone
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator

from app.api.deps import get_current_user, require_verified_professional
from app.models.appointment import STATUS_CONFIRMED, STATUS_DECLINED
from app.services import appointments as svc
from app.utils.ratelimit import chat_limiter

router = APIRouter()


class BookRequest(BaseModel):
    professional_id: str
    preferred_date: datetime
    note: str = Field(default="", max_length=500)
    session_id: Optional[str] = Field(default=None, max_length=100)  # chat to summarise for the clinician

    @field_validator("preferred_date")
    @classmethod
    def _not_in_past(cls, v: datetime) -> datetime:
        # Naive datetimes are treated as UTC (as stored); aware ones are normalised to it.
        utc = v.astimezone(timezone.utc).replace(tzinfo=None) if v.tzinfo else v
        if utc < datetime.utcnow():
            raise ValueError("preferred_date must be in the future")
        return v


@router.get("/clinicians")
async def clinicians(_user: dict = Depends(get_current_user)):
    """List verified clinicians a member can book."""
    return await svc.list_clinicians()


@router.post("/")
async def book(payload: BookRequest, current_user: dict = Depends(get_current_user)):
    """Request a session with a verified clinician."""
    # Each booking costs an LLM referral brief and notifies a clinician: share the chat quota.
    if not chat_limiter.allow(current_user["id"]):
        raise HTTPException(status_code=429, detail="Too many requests — please try again in a moment.")
    return await svc.book(current_user["id"], payload.professional_id, payload.preferred_date,
                          payload.note, payload.session_id)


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


def _ics_escape(text: str) -> str:
    """Escape a text value per RFC 5545 §3.3.11 (backslash, semicolons, commas, newlines)."""
    return text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\r\n", "\\n").replace("\n", "\\n").replace("\r", "\\n")


@router.get("/{appointment_id}/ics")
async def get_ics(appointment_id: str, current_user: dict = Depends(get_current_user)):
    """Generate an ICS calendar invite for an appointment."""
    from fastapi.responses import Response
    from datetime import timedelta

    appt = await svc.get_appointment(appointment_id, current_user["id"])
    dt = appt["preferred_date"]
    end_dt = dt + timedelta(minutes=50)

    dt_str = dt.strftime("%Y%m%dT%H%M%S")
    end_dt_str = end_dt.strftime("%Y%m%dT%H%M%S")
    now_str = datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
    note = _ics_escape(appt.get("note") or "Therapy session")
    clinician = _ics_escape(appt.get("clinician_name") or "Clinician")
    # RFC 5545 VEVENT STATUS is TENTATIVE | CONFIRMED | CANCELLED.
    appt_status = {"requested": "TENTATIVE", "confirmed": "CONFIRMED"}.get(appt.get("status"), "CANCELLED")

    ics_content = f"""BEGIN:VCALENDAR
VERSION:2.0
PRODID:-//Psychology Agent//EN
BEGIN:VEVENT
UID:{appt['id']}@psychologyagent.local
DTSTAMP:{now_str}
DTSTART:{dt_str}Z
DTEND:{end_dt_str}Z
SUMMARY:Therapy Session with {clinician}
DESCRIPTION:{note}
STATUS:{appt_status}
BEGIN:VALARM
TRIGGER:-PT15M
ACTION:DISPLAY
DESCRIPTION:Reminder
END:VALARM
END:VEVENT
END:VCALENDAR"""

    return Response(
        content=ics_content,
        media_type="text/calendar",
        headers={"Content-Disposition": f"attachment; filename=appointment_{appointment_id}.ics"}
    )
