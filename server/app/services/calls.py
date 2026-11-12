"""
Voice calls between a member and the counsellor who claimed their flagged chat,
plus the counsellor's care notes that Aria reads afterwards.

Signaling only: the audio itself is browser-to-browser WebRTC. Each signal is relayed
to the other party over the WebSocket they already hold (member chat socket or the
professional feed), so a call can only exist while a counsellor holds the session.
"""

from datetime import datetime, timedelta
from typing import Optional

from fastapi import HTTPException, status

from app.services import consent as consent_svc
from app.services.chat import get_session
from app.utils.database import get_collection
from app.utils.websocket import manager

SIGNAL_KINDS = ("ring", "accept", "decline", "offer", "answer", "ice", "hangup")
NOTES_FOR_ARIA = 2        # newest notes Aria sees
NOTES_WINDOW_DAYS = 30


def _name(user: dict) -> str:
    return user.get("display_name") or user.get("username") or ""


async def relay_signal(user: dict, session_id: str, kind: str, data: Optional[dict]) -> dict:
    """Pass one call signal to the other party of a claimed session."""
    session = await get_session(session_id)
    if not session:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    pro_id, member_id = session.get("taken_over_by"), session.get("user_id")
    if not (session.get("human_controlled") and pro_id):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT,
                            detail="Calls are available once a counsellor has joined this chat")
    if user["id"] == member_id:
        to, role = pro_id, "member"
    elif user["id"] == pro_id:
        to, role = member_id, "counsellor"
    else:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not your call")

    await manager.send_personal_message(
        {"type": "call_signal", "session_id": session_id, "kind": kind, "data": data,
         "from": role, "from_name": _name(user)}, to)
    if kind == "accept":  # a clinician in voice contact with the member: audit it
        await consent_svc.log_access(pro_id, "professional", member_id, "voice_call", session_id)
    return {"delivered": to in manager.active_connections}


async def _taken_by(pro: dict, session_id: str) -> dict:
    """The escalation through which this counsellor took the chat (also after hand-back)."""
    esc = await get_collection("escalations").find_one({"session_id": session_id, "claimed_by": pro["id"]})
    if not esc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                            detail="Only the counsellor who took this chat can see or leave notes")
    return esc


async def save_care_note(pro: dict, session_id: str, text: str) -> dict:
    """A note for Aria from the counsellor who took this chat (also after hand-back)."""
    esc = await _taken_by(pro, session_id)
    doc = {"user_id": esc["user_id"], "session_id": session_id, "by": pro["id"], "by_name": _name(pro),
           "text": text.strip(), "at": datetime.utcnow()}
    await get_collection("care_notes").insert_one(doc)
    return {"saved": True, "at": doc["at"]}


async def list_care_notes(pro: dict, session_id: str) -> list:
    """The notes left on this chat, newest first, for the counsellor who took it."""
    await _taken_by(pro, session_id)
    return await get_collection("care_notes").find(
        {"session_id": session_id}, {"_id": 0, "text": 1, "at": 1, "by_name": 1}).sort("at", -1).to_list(50)


async def care_notes_context(user_id: str) -> str:
    """The latest counsellor notes for the composer ("" if none). Never shown to the member."""
    since = datetime.utcnow() - timedelta(days=NOTES_WINDOW_DAYS)
    notes = await get_collection("care_notes").find(
        {"user_id": user_id, "at": {"$gte": since}}).sort("at", -1).to_list(NOTES_FOR_ARIA)
    return "\n".join(f"- {n['at']:%d %b}: {n['text']}" for n in notes)
