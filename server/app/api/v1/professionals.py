"""
Professional dashboard API (verified professionals only).

- escalation queue: list / claim (take over) / close (hand back to the bot)
- clients: consented + escalated, with gated profile/transcript views (logged)
- send a message into a taken-over session (relayed live to the user)
- WS feed: receive escalation notifications in real time
"""

from typing import Optional

from fastapi import APIRouter, Depends, File, Form, UploadFile, WebSocket, WebSocketDisconnect, status
from pydantic import BaseModel, Field

from app.api.deps import require_professional, require_verified_professional
from app.services import escalation as escalation_svc
from app.services import professionals as prof_svc
from app.services import credentials as cred_svc
from app.services.auth import get_user_by_id
from app.utils.security import redeem_ws_ticket
from app.utils.websocket import manager

router = APIRouter()


class ProMessageRequest(BaseModel):
    content: str = Field(..., min_length=1, max_length=5000)


@router.post("/me/credential")
async def upload_my_credential(
    file: UploadFile = File(...),
    qualification: str = Form(...),
    license_number: str = Form(...),
    pro: dict = Depends(require_professional),
):
    """Submit (or replace) the certificate an admin reviews before verifying you."""
    data = await file.read(cred_svc.MAX_BYTES + 1)
    return await cred_svc.save(pro["id"], file.filename or "certificate", data, qualification, license_number)


@router.get("/me/credential")
async def get_my_credential(pro: dict = Depends(require_professional)):
    """Your application: what you submitted (no file) and the review status."""
    return await cred_svc.mine(pro["id"])


@router.get("/escalations")
async def get_escalations(
    status_filter: Optional[str] = None,
    pro: dict = Depends(require_verified_professional),
):
    """The escalation queue (open + claimed by default); `closed` = the sessions you handed back."""
    return await escalation_svc.list_escalations(status_filter, pro["id"])


@router.post("/escalations/{escalation_id}/claim")
async def claim(escalation_id: str, pro: dict = Depends(require_verified_professional)):
    """Claim an escalation and take over the live session (bot steps back)."""
    escalation = await escalation_svc.claim_escalation(escalation_id, pro["id"])
    # Let the member know a clinician has joined (banner + stop bot typing) right away.
    await manager.send_personal_message(
        {"type": "control", "human_controlled": True, "session_id": escalation.get("session_id")},
        escalation.get("user_id"),
    )
    from app.services.handoff import notify_member
    await notify_member(escalation, "joined")
    # Other clinicians' queues must flip to "claimed" now, not on their next reconnect.
    await manager.notify_professionals({"type": "escalation", "item": escalation})
    return escalation


class AvailabilityRequest(BaseModel):
    availability: str = Field(..., pattern="^(available|busy|away)$")


@router.put("/me/availability")
async def set_my_availability(body: AvailabilityRequest, pro: dict = Depends(require_verified_professional)):
    """On-call status: available (alerted first), busy (alerted from step 2), away (never)."""
    await prof_svc.set_availability(pro["id"], body.availability)
    return {"availability": body.availability}


@router.get("/me/availability")
async def get_my_availability(pro: dict = Depends(require_verified_professional)):
    # never set: on call only while the dashboard is open (see services.professionals.recipients)
    return {"availability": pro.get("availability") or "auto"}


@router.post("/escalations/{escalation_id}/ack")
async def ack(escalation_id: str, pro: dict = Depends(require_verified_professional)):
    """"I'm on it": stop the alert ladder and tell the member a counsellor is coming."""
    escalation = await escalation_svc.ack_escalation(escalation_id, pro["id"])
    await manager.notify_professionals({"type": "escalation", "item": escalation})
    return escalation


@router.post("/escalations/{escalation_id}/close")
async def close(escalation_id: str, pro: dict = Depends(require_verified_professional)):
    """Close an escalation and return control to the bot."""
    escalation = await escalation_svc.close_escalation(escalation_id, pro["id"])
    if escalation.get("released"):
        await manager.send_personal_message(
            {"type": "control", "human_controlled": False, "session_id": escalation.get("session_id")},
            escalation.get("user_id"),
        )
    await manager.notify_professionals({"type": "escalation", "item": escalation})
    return escalation


@router.get("/clients")
async def clients(pro: dict = Depends(require_verified_professional)):
    """Clients visible to you: those who consented + those escalated to you."""
    return await prof_svc.list_clients(pro["id"])


@router.get("/clients/{user_id}/profile")
async def client_profile(user_id: str, pro: dict = Depends(require_verified_professional)):
    """View a client's Profile Card (consent or active claim required; logged)."""
    return await prof_svc.view_profile(pro, user_id)


@router.get("/clients/{user_id}/sessions")
async def client_sessions(user_id: str, pro: dict = Depends(require_verified_professional)):
    """A client's conversations (transcript consent required)."""
    return await prof_svc.list_client_sessions(pro, user_id)


@router.get("/sessions/{session_id}/transcript")
async def session_transcript(session_id: str, pro: dict = Depends(require_verified_professional)):
    """View a session transcript (consent or active claim required; logged)."""
    return await prof_svc.view_transcript(pro, session_id)


@router.post("/sessions/{session_id}/message")
async def send_session_message(
    session_id: str,
    payload: ProMessageRequest,
    pro: dict = Depends(require_verified_professional),
):
    """Reply in a session you've taken over (delivered live to the user)."""
    return await prof_svc.send_message(pro, session_id, payload.content)


@router.websocket("/ws")
async def professional_feed(websocket: WebSocket):
    """Real-time escalation feed for verified professionals.

    Connect: ws://.../api/v1/professionals/ws?ticket=<POST /auth/ws-ticket>
    """
    uid = redeem_ws_ticket(websocket.query_params.get("ticket"))
    if not uid:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    user = await get_user_by_id(uid)
    if (
        not user
        or not user.get("is_active", True)
        or user.get("role") != "professional"
        or not user.get("is_verified", False)
    ):
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    user_id = str(user["_id"])
    await manager.connect(websocket, user_id)
    manager.register_professional(user_id)
    try:
        # Send the current open queue on connect.
        await manager.send_personal_message(
            {"type": "escalation_queue", "items": await escalation_svc.list_escalations()},
            user_id,
        )
        while True:
            await websocket.receive_text()  # keep-alive; feed is server→client
    except WebSocketDisconnect:
        manager.disconnect(websocket, user_id)
        # Only leave the feed once this professional has no sockets left.
        if user_id not in manager.active_connections:
            manager.unregister_professional(user_id)
    except Exception as e:  # noqa: BLE001
        print(f"professional WS error: {e}")
        manager.disconnect(websocket, user_id)
        if user_id not in manager.active_connections:
            manager.unregister_professional(user_id)
