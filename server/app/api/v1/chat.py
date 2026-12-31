"""
Chat API Routes
WebSocket chat, session management, message history

Author: Vignesh (Backend Developer)
"""

import time
import asyncio
import os
import weakref
import random
import time
from datetime import datetime

import httpx
from fastapi import APIRouter, File, Query, Request, Response, UploadFile, WebSocket, WebSocketDisconnect, Depends, HTTPException, status
from typing import List, Optional
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.api.deps import get_current_user, security
from app.schemas.message import (
    SessionCreate,
    SessionResponse,
    MessageResponse,
    ChatHistoryResponse
)
from app.services.chat import (
    create_session,
    get_user_sessions,
    get_session,
    save_message,
    get_session_messages,
    mark_crisis_detected,
    mark_escalated,
    fold_older_messages,
    CONTEXT_RECENT,
    maybe_retitle,
    rename_session,
    delete_session,
)
from app.services.auth import get_user_by_id
from app.services.calls import care_notes_context
from app.services.brain import process_message, to_metadata, to_orchestration, generate_greeting, risk_mention_window_days
from core.background import spawn  # brain/ is on sys.path via app.services.brain
from app.services.profile import update_profile_after_turn, get_profile, recent_risk_mentions, record_risk_mention, flush_card
from app.services.escalation import brief_escalation, create_escalation, save_evidence
from app.utils.websocket import manager
from app.utils.security import redeem_ws_ticket
from app.utils.ratelimit import chat_limiter, transcribe_limiter, speak_limiter


router = APIRouter()


async def _maybe_persist_trace(session_id: str, orchestration: dict) -> None:
    """Persist a sampled, de-identified orchestration trace for telemetry (10% sample rate)."""
    if random.random() >= 0.10:
        return
    from app.utils.database import get_collection
    trace_doc = {
        "session_id": session_id,
        "created_at": datetime.utcnow(),
        "total_ms": orchestration.get("total_ms", 0),
        "llm_calls": orchestration.get("llm_calls", 0),
        "agents": orchestration.get("agents", []),
        "models": orchestration.get("models", []),
        "steps": orchestration.get("steps", []),
        "events": orchestration.get("events", []),
    }
    try:
        await get_collection("production_traces").insert_one(trace_doc)
    except Exception as e:
        print(f"⚠ trace persistence skipped: {e}")


async def _audit_and_score(
    session_id: str,
    user_id: str,
    user_message: str,
    agent_message: str,
    run_ctrs: bool = False,
    turn_count: int = 0,
) -> None:
    """Fire-and-forget: run 4-label classifier, and optionally CTRS scorer."""
    import sys as _sys
    import os as _os
    # chat.py lives at server/app/api/v1/chat.py — four dirname calls reach server/
    _brain = _os.path.join(
        _os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))),
        "brain",
    )
    if _brain not in _sys.path:
        _sys.path.insert(0, _brain)

    # Skip the 4-label classifier for the synthetic sentinel written on disconnect —
    # audit_response writes to safety_violations, so we must not feed it fake text.
    if user_message != "[session end]":
        try:
            from safety.aria_response_classifier import audit_response
            await audit_response(session_id, user_id, user_message, agent_message)
        except Exception as e:
            print(f"⚠ safety audit skipped: {e}")

    if run_ctrs and turn_count >= 4:
        try:
            from eval.ctrs import score_session
            await score_session(session_id, user_id, turn_count)
        except Exception as e:
            print(f"⚠ CTRS scoring skipped: {e}")

    # The chat (or the whole account) may have been deleted while the judges ran, which
    # takes seconds. Its own cleanup already passed, so remove what we just wrote.
    if not await get_session(session_id):
        from app.utils.database import get_collection
        for name in ("ctrs_scores", "safety_violations"):
            await get_collection(name).delete_many({"session_id": session_id})


def _flags_crisis(result: dict) -> bool:
    """Should this turn mark the session crisis-detected?

    When the safety screen was unavailable (LLM outage) the brain fails closed to
    MEDIUM for routing, but that alone must not flag every session during an outage.
    A HIGH/CRITICAL level (e.g. from the keyword net) still flags.
    """
    level = result.get("crisis_level")
    if level in (None, "none", "low"):
        return False
    unverified = (((result.get("analysis") or {}).get("safety") or {}).get("safety_unverified"))
    return not (unverified and level == "medium")


# ponytail: in-process per-user locks (single instance, like the rate limiter); a Redis
# lock if the API ever runs as several replicas. Weak values: idle users' locks vanish.
_turn_locks: "weakref.WeakValueDictionary[str, asyncio.Lock]" = weakref.WeakValueDictionary()


def _turn_lock(user_id: str) -> asyncio.Lock:
    lock = _turn_locks.get(user_id)
    if lock is None:
        lock = _turn_locks[user_id] = asyncio.Lock()
    return lock


# Graduated escalation: care stage -> clinician-queue priority.
_STAGE_PRIORITY = {"engage_1": "low", "engage_2": "medium", "escalate": "high"}


async def _apply_safety(session_id: str, user_id: str, result: dict, prior_mentions: int) -> None:
    """After a brain turn (WebSocket and REST alike): session flags, the user's ideation
    counter, and the clinician queue — a quiet low/medium flag for early mentions of
    suicidal thoughts, a full escalation only for imminent danger or repeated mentions."""
    stage = result.get("risk_stage") or ""
    escalate = bool(result.get("should_escalate"))
    priority = "high" if escalate else _STAGE_PRIORITY.get(stage)
    reason = "immediate_human" if escalate else f"suicidal ideation ({stage.replace('_', ' ')})"
    signs = result.get("evidence") or []
    if not priority and result.get("triage_action") == "suggest_professional" and any(
            s["sign"] in ("passive_wish", "ideation", "method") and s.get("when") != "past" for s in signs):
        # The screener saw no ideation, but verified words made Aria suggest a professional.
        priority, reason = "low", "possible suicidal thoughts (quiet flag)"

    async def step(what: str, coro) -> None:
        # Each step on its own: a failed write must never skip the alert to a human, and must
        # never stop the reply (which may carry the helplines) from reaching the member.
        try:
            await coro
        except Exception as e:  # noqa: BLE001
            print(f"⚠ safety step failed ({what}) for session {session_id}: {type(e).__name__}: {e}")

    if priority:  # the alert first: it is the one step a person's safety depends on
        await step("escalation", _raise_escalation(
            session_id, user_id, priority, reason=reason,
            mention_count=prior_mentions + (1 if stage else 0)))
    if _flags_crisis(result):
        await step("crisis flag", mark_crisis_detected(session_id))
    if stage:
        # Counted before the next turn starts (turns are serialised per user).
        await step("risk mention", record_risk_mention(user_id))
    if escalate:
        await step("escalated flag", mark_escalated(session_id))
    if priority:
        await step("evidence", save_evidence(session_id, user_id, signs))


async def _raise_escalation(session_id: str, user_id: str, priority: str, reason: str,
                            mention_count: int) -> bool:
    """Create or raise the session's escalation; on a change, alert clinicians and write the
    brief. Returns True if anything changed (a repeat at the same priority is a no-op)."""
    item, changed = await create_escalation(session_id, user_id, reason=reason, priority=priority,
                                            mention_count=mention_count)
    if not (item and changed):
        return False
    await manager.notify_professionals({"type": "escalation", "item": item})
    # Then attach the doctor's summary and push the updated item to the queue.
    why = ("Aria escalated this conversation for a human now (imminent risk, or suicidal "
           "thoughts repeated within the week)." if priority == "high" else
           f"Flagged for clinician awareness at {priority} priority: {item.get('reason', '')}. "
           "Not yet escalated; Aria is continuing to support the member.")
    spawn(brief_escalation(item["id"], user_id, session_id, why), "escalation brief")
    return True


def _keyword_says_escalate(message: str, prior_mentions: int) -> bool:
    """The deterministic net alone already means "a human now" (no model call)."""
    from core import triage
    from core.analysis import imminence_cues
    from core.enums import CrisisLevel, max_crisis
    from tools.crisis import detect_crisis
    kw = detect_crisis(message)
    level = CrisisLevel(kw.level.value)
    # The brain's own deterministic rule: a plan / means cue with risk >= medium is imminent.
    if level in (CrisisLevel.MEDIUM, CrisisLevel.HIGH) and imminence_cues(message, kw.hints, kw.keywords_found):
        level = max_crisis(level, CrisisLevel.CRITICAL)
    return triage.escalation_stage(level, level == CrisisLevel.CRITICAL, prior_mentions) == triage.ESCALATE


async def _relay_to_counsellor(session_id: str, user_id: str, session: dict, content: str) -> bool:
    """A counsellor holds this chat: pass the member's message on to them.

    Nobody may sit unheard behind an abandoned claim. If the counsellor is not connected,
    they are alerted on their other channels, and the sweeper reopens the alert after
    HANDOFF_CLAIM_IDLE_S. If the message itself says danger, the alert is reopened at once
    and this returns False: the chat is Aria's again and the caller runs a normal turn."""
    from app.services.escalation import note_member_waiting, reopen_claim
    pro = session.get("taken_over_by")
    online = bool(pro) and pro in manager.active_connections
    if not online:
        prior = recent_risk_mentions(await get_profile(user_id), risk_mention_window_days())
        if _keyword_says_escalate(content, prior) and await reopen_claim(
                session_id, "member in danger while the counsellor was not connected"):
            return False
    await manager.send_personal_message(
        {"type": "user_message", "sender": "user", "content": content, "session_id": session_id}, pro)
    if await note_member_waiting(session_id) and not online:
        from app.services.handoff import alert_claimer
        spawn(alert_claimer(session_id), "claimer alert")
    return True


async def _save_reply(session_id: str, text: str, metadata: dict) -> Optional[str]:
    """Store Aria's reply. A failed write is logged, not raised: the member still gets the
    reply (it may carry the helplines); only its place in the history is lost."""
    try:
        return str((await save_message(session_id, "agent", text, metadata=metadata)).id)
    except Exception as e:  # noqa: BLE001
        print(f"⚠ reply not saved for session {session_id}: {type(e).__name__}: {e}")
        return None


def _trouble_message(user_message: str) -> str:
    """What the member sees when a turn fails. If their words carry risk, the helplines go with it."""
    msg = "I'm having trouble responding right now — please try again."
    try:
        from prompts.templates import top_crisis_lines
        from tools.crisis import detect_crisis
        if detect_crisis(user_message).level.value in ("medium", "high", "critical"):
            msg += ("\n\nIf you are in danger or need someone now, please reach a person straight away:\n"
                    + top_crisis_lines(_brain_region()))
    except Exception:  # noqa: BLE001 - never fail while reporting a failure
        pass
    return msg


def _brain_region() -> str:
    from core.config import settings as brain_settings
    return brain_settings.default_region


async def _handed_off(session_id: str, session: Optional[dict]) -> bool:
    """Has this chat reached a human? Not if its last alert expired unanswered or was dismissed."""
    if not (session or {}).get("escalated_to_professional"):
        return False
    from app.services.escalation import handoff_lapsed
    return not await handoff_lapsed(session_id)


async def _keyword_escalation(session_id: str, user_id: str, message: str, prior_mentions: int) -> bool:
    """Keyword fast-path, BEFORE the brain: if the deterministic net alone already means
    "escalate now" (imminent danger, or a repeated ideation mention), alert a human
    immediately, so crisis alert latency never depends on the LLM provider. Uses the same
    graduated-care rule as the brain (first and second ideation mentions are not escalated
    here). The post-turn _apply_safety then finds the escalation and does not re-alert."""
    if not _keyword_says_escalate(message, prior_mentions):
        return False
    await mark_crisis_detected(session_id)
    await mark_escalated(session_id)
    return await _raise_escalation(session_id, user_id, "high", reason="immediate_human",
                                   mention_count=prior_mentions + 1)


@router.get("/handoff-status")
async def handoff_status(current_user: dict = Depends(get_current_user)):
    """The member's live handoff (alerted / acknowledged / joined / fallback) or null."""
    from app.services.handoff import member_status
    return await member_status(current_user["id"])


class ChatMessageRequest(BaseModel):
    """REST chat message request."""
    model_config = ConfigDict(str_strip_whitespace=True)  # "   " fails min_length, not the brain
    content: str = Field(..., min_length=1, max_length=5000)
    session_id: Optional[str] = None


@router.post("/sessions", response_model=SessionResponse, status_code=status.HTTP_201_CREATED)
async def create_new_session(
    session_data: SessionCreate,
    current_user: dict = Depends(get_current_user)
):
    """
    Create a new chat session
    
    Requires authentication
    """
    session = await create_session(current_user["id"])
    
    return SessionResponse(
        id=str(session.id),
        session_id=session.session_id,
        user_id=session.user_id,
        is_active=session.is_active,
        crisis_detected=session.crisis_detected,
        escalated_to_professional=session.escalated_to_professional,
        message_count=session.message_count,
        created_at=session.created_at,
        updated_at=session.updated_at
    )


@router.get("/sessions", response_model=List[SessionResponse])
async def get_my_sessions(
    current_user: dict = Depends(get_current_user),
    limit: int = Query(10, ge=1, le=100),
    non_empty: bool = Query(False, description="Only chats with messages, by latest activity"),
):
    """
    Get current user's chat sessions

    Returns list of sessions (most recent first). non_empty=true powers "Your chats".
    """
    sessions = await get_user_sessions(current_user["id"], limit, non_empty=non_empty)
    
    return [
        SessionResponse(
            id=session["id"],
            session_id=session["session_id"],
            user_id=session["user_id"],
            is_active=session["is_active"],
            crisis_detected=session.get("crisis_detected", False),
            escalated_to_professional=session.get("escalated_to_professional", False),
            human_controlled=bool(session.get("human_controlled")),
            title=session.get("title"),
            last_preview=session.get("last_preview"),
            message_count=session.get("message_count", 0),
            created_at=session["created_at"],
            updated_at=session["updated_at"]
        )
        for session in sessions
    ]


class RenameChatRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    title: str = Field(..., min_length=1, max_length=80)


@router.patch("/sessions/{session_id}")
async def rename_chat(session_id: str, body: RenameChatRequest, current_user: dict = Depends(get_current_user)):
    """Rename one of your chats (a manual title is never auto-replaced)."""
    try:
        return await rename_session(session_id, current_user["id"], body.title)
    except LookupError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat not found")
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e))


@router.delete("/sessions/{session_id}")
async def delete_chat(session_id: str, current_user: dict = Depends(get_current_user)):
    """Delete one of your chats and its messages (not while a counsellor is involved)."""
    try:
        return await delete_session(session_id, current_user["id"])
    except LookupError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat not found")
    except PermissionError as e:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e))


@router.get("/sessions/{session_id}/history", response_model=ChatHistoryResponse)
async def get_chat_history(
    session_id: str,
    current_user: dict = Depends(get_current_user)
):
    """
    Get chat history for a session
    
    Returns session info and all messages
    """
    # Get session
    session = await get_session(session_id)
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Session not found"
        )
    
    # Verify session belongs to user
    if session["user_id"] != current_user["id"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to access this session"
        )
    
    # Get messages
    messages = await get_session_messages(session_id)
    
    return ChatHistoryResponse(
        session=SessionResponse(
            id=session["id"],
            session_id=session["session_id"],
            user_id=session["user_id"],
            is_active=session["is_active"],
            crisis_detected=session.get("crisis_detected", False),
            escalated_to_professional=session.get("escalated_to_professional", False),
            human_controlled=bool(session.get("human_controlled")),
            title=session.get("title"),
            last_preview=session.get("last_preview"),
            message_count=session.get("message_count", 0),
            created_at=session["created_at"],
            updated_at=session["updated_at"]
        ),
        messages=[
            MessageResponse(
                id=msg["id"],
                session_id=msg["session_id"],
                sender_type=msg["sender_type"],
                content=msg["content"],
                metadata=msg.get("metadata"),
                created_at=msg["created_at"]
            )
            for msg in messages
        ]
    )


@router.get("/greeting")
async def get_greeting(current_user: dict = Depends(get_current_user)):
    """Return a warm, context-aware opening message for the chat.

    Personalised from the user's rolling Profile Card (continuity for returning
    members), or a friendly welcome for someone new. Best-effort: always returns
    a usable greeting even if the brain/profile is unavailable.
    """
    # A new chat is opening: fold turns still queued for the card into it, so this chat's
    # replies see an up-to-date card. Background — the greeting must not wait on it.
    async def _flush():
        try:
            await flush_card(current_user["id"])
        except Exception as e:  # noqa: BLE001
            print(f"⚠ card flush skipped: {e}")
    spawn(_flush(), "card flush")
    try:
        # An LLM call per page load: share the chat quota (over it → the static fallback).
        if not chat_limiter.allow(current_user["id"]):
            raise RuntimeError("greeting rate-limited")
        profile = await get_profile(current_user["id"])
        greeting = await generate_greeting(profile)
        returning = bool(profile and int(profile.get("turn_count", 0) or 0) > 0)
    except Exception as e:  # noqa: BLE001
        print(f"⚠ greeting fallback: {e}")
        greeting = "Hi, I'm Aria 🌿 I'm really glad you're here. How are you feeling today?"
        returning = False
    return {"greeting": greeting, "returning": returning}


@router.post("/message")
async def post_chat_message(
    payload: ChatMessageRequest,
    current_user: dict = Depends(get_current_user),
):
    """
    Send a chat message and receive the brain's reply (REST).

    Creates a session automatically if `session_id` is not provided. Persists both
    the user message and the agent reply (with analysis metadata).
    """
    # Basic abuse guard on the expensive multi-agent path.
    if not chat_limiter.allow(current_user["id"]):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="You’re sending messages very quickly — take a breath and try again in a moment.",
        )

    # Resolve or create the session.
    if payload.session_id:
        session = await get_session(payload.session_id)
        if not session or session["user_id"] != current_user["id"]:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
        session_id = payload.session_id
    else:
        new_session = await create_session(current_user["id"])
        session_id = new_session.session_id

    # One turn per user at a time: two quick messages would otherwise both read the
    # same suicidal-ideation count and both be treated as a first mention.
    async with _turn_lock(current_user["id"]):
        try:
            return await _rest_turn(session_id, current_user, payload)
        except HTTPException:
            raise
        except Exception as e:  # noqa: BLE001 - same promise as the WebSocket path
            print(f"⚠ REST turn failed for session {session_id}: {type(e).__name__}: {e}")
            raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                                detail=_trouble_message(payload.content))


async def _rest_turn(session_id: str, current_user: dict, payload: ChatMessageRequest) -> dict:
    # Persist the user message.
    await save_message(session_id, "user", payload.content)

    # If a professional has taken over this session, relay to them — don't run the bot.
    live_session = await get_session(session_id)
    if live_session and live_session.get("human_controlled"):
        if await _relay_to_counsellor(session_id, current_user["id"], live_session, payload.content):
            return {
                "session_id": session_id,
                "response": None,
                "human_controlled": True,
                "notice": "A professional is currently with you in this conversation.",
            }
        live_session = await get_session(session_id)  # handed back: Aria answers this message

    # Gather history (excluding the just-sent message), then run the brain.
    # The just-sent message + the verbatim window; older turns arrive via the chat summary.
    messages = await get_session_messages(session_id, limit=CONTEXT_RECENT + 1)
    history = [{"role": m["sender_type"], "content": m["content"]} for m in messages[:-1]]

    profile = await get_profile(current_user["id"])  # cross-session continuity for the composer
    prior_mentions = recent_risk_mentions(profile, risk_mention_window_days())
    await _keyword_escalation(session_id, current_user["id"], payload.content, prior_mentions)
    result = await process_message(payload.content, history, profile, session_id=session_id,
                                   prior_risk_mentions=prior_mentions,
                                   session_summary=(live_session or {}).get("context_summary", ""),
                                   handed_off=await _handed_off(session_id, live_session),
                                   care_notes=await care_notes_context(current_user["id"]))
    metadata = to_metadata(result)

    # A professional may have claimed the session while the brain was composing —
    # re-check before replying so the bot doesn't talk over a clinician.
    live_session = await get_session(session_id)
    if live_session and live_session.get("human_controlled"):
        await _apply_safety(session_id, current_user["id"], result, prior_mentions)
        await manager.send_personal_message(
            {"type": "user_message", "sender": "user", "content": payload.content, "session_id": session_id},
            live_session.get("taken_over_by"),
        )
        return {
            "session_id": session_id,
            "response": None,
            "human_controlled": True,
            "notice": "A professional is currently with you in this conversation.",
        }

    message_id = await _save_reply(session_id, result["response"], metadata)

    # Fire-and-forget safety audit
    spawn(_audit_and_score(
        session_id, current_user["id"], payload.content, result["response"]
    ))

    # Session flags, ideation counter, clinician queue (graduated).
    await _apply_safety(session_id, current_user["id"], result, prior_mentions)

    # Fold this turn into the user's Profile Card. This costs a full LLM round-trip
    # and only affects FUTURE turns, so it must not hold up this reply.
    async def _update_profile():
        try:
            await update_profile_after_turn(current_user["id"], payload.content, result["response"], result)
        except Exception as e:  # noqa: BLE001
            print(f"⚠ profile update skipped: {e}")

    spawn(_update_profile(), "profile update")
    spawn(fold_older_messages(session_id), "chat summary")
    spawn(maybe_retitle(session_id), "chat title")

    orchestration = to_orchestration(result)

    # Production trace persistence (sampled, de-identified)
    if orchestration:
        await _maybe_persist_trace(session_id, orchestration)

    return {
        "session_id": session_id,
        "response": result["response"],
        "message_id": message_id,
        **metadata,
        "orchestration": orchestration,
    }


async def _ws_turn(session_id: str, user_id: str, user_message: str) -> None:
    """One WebSocket chat turn: save, relay or run the brain, reply."""
    # The chat may have been deleted in another tab while this socket stayed open: writing
    # to it would leave messages (and alerts) that nothing can ever show or delete.
    if not await get_session(session_id):
        await manager.send_personal_message(
            {"type": "error", "message": "This chat was deleted. Start a new chat to keep talking.",
             "session_id": session_id, "unsaved": True}, user_id)
        return
    # Save user message
    await save_message(session_id, "user", user_message)

    # Echo user message back
    await manager.send_personal_message(
        {
            "type": "user_message",
            "sender": "user",
            "content": user_message,
            "session_id": session_id
        },
        user_id
    )

    # If a professional has taken over, relay to them and skip the bot.
    live_session = await get_session(session_id)
    if live_session and live_session.get("human_controlled"):
        # Tell this member too: a tab that missed the control frame is otherwise stuck
        # on the typing indicator with Send disabled.
        if await _relay_to_counsellor(session_id, user_id, live_session, user_message):
            await manager.send_personal_message(
                {"type": "control", "human_controlled": True, "session_id": session_id}, user_id)
            return
        live_session = await get_session(session_id)  # handed back: Aria answers this message

    # Get conversation history
    messages = await get_session_messages(session_id, limit=CONTEXT_RECENT + 1)  # same window as REST: transport must not change what Aria remembers
    conversation_history = [
        {"role": msg["sender_type"], "content": msg["content"]}
        for msg in messages[:-1]  # Exclude the just-sent message
    ]

    # Run the multi-agent brain (in-process), with the Profile Card for continuity
    profile = await get_profile(user_id)

    # Live orchestration status: light up each agent in the UI as it runs, so the
    # wait reads as visible work instead of a frozen spinner.
    loop = asyncio.get_running_loop()

    def _progress(update: dict) -> None:
        # Steps that run in worker threads (RAG / memory lookups) report here too, and only
        # the event loop's own thread can schedule the WebSocket send.
        msg = {"type": "agent_progress", "session_id": session_id, **update}
        loop.call_soon_threadsafe(
            lambda: spawn(manager.send_personal_message(msg, user_id), "agent progress"))

    # Stream the draft word by word (the brain only streams benign, no-risk turns; the
    # final agent_message always carries the reviewed reply and replaces the draft).
    # Chunks are coalesced to ~20 frames/s so a small instance isn't flooded.
    pending: list = []
    last_sent = [0.0]
    streamed = [False]

    async def _delta(text: str) -> None:
        pending.append(text)
        now = time.monotonic()
        if now - last_sent[0] >= 0.05:
            last_sent[0] = now
            chunk = "".join(pending)
            pending.clear()
            streamed[0] = True
            await manager.send_personal_message(
                {"type": "agent_delta", "session_id": session_id, "delta": chunk}, user_id)

    prior_mentions = recent_risk_mentions(profile, risk_mention_window_days())
    await _keyword_escalation(session_id, user_id, user_message, prior_mentions)
    result = await process_message(user_message, conversation_history, profile,
                                   session_id=session_id, on_progress=_progress,
                                   prior_risk_mentions=prior_mentions,
                                   session_summary=(live_session or {}).get("context_summary", ""),
                                   handed_off=await _handed_off(session_id, live_session),
                                   on_delta=_delta, care_notes=await care_notes_context(user_id))
    agent_message = result.get("response", "I'm having trouble responding right now.")
    metadata = to_metadata(result)

    # A professional may have claimed the session while the brain was
    # composing — re-check before replying so we don't double up.
    live_session = await get_session(session_id)
    if live_session and live_session.get("human_controlled"):
        await _apply_safety(session_id, user_id, result, prior_mentions)
        if streamed[0]:  # drop the half-shown draft: a clinician is answering instead
            await manager.send_personal_message(
                {"type": "stream_cancel", "session_id": session_id}, user_id)
        await manager.send_personal_message(
            {"type": "user_message", "sender": "user", "content": user_message,
             "session_id": session_id},
            live_session.get("taken_over_by"),
        )
        return

    # Save agent response with analysis metadata
    message_id = await _save_reply(session_id, agent_message, metadata)

    # Session flags, ideation counter, clinician queue (graduated).
    await _apply_safety(session_id, user_id, result, prior_mentions)

    # Send agent response to user (live orchestration trace included)
    orchestration = to_orchestration(result)
    await manager.send_personal_message(
        {
            "type": "agent_message",
            "sender": "agent",
            "content": agent_message,
            "session_id": session_id,
            "message_id": message_id,
            "metadata": metadata,
            "orchestration": orchestration,
        },
        user_id
    )

    # Fold this turn into the user's Profile Card. A full LLM round-trip that only
    # affects FUTURE turns, so it runs after the reply is sent (as on REST).
    async def _update_profile():
        try:
            await update_profile_after_turn(user_id, user_message, agent_message, result)
        except Exception as e:  # noqa: BLE001
            print(f"⚠ profile update skipped: {e}")

    spawn(_update_profile(), "profile update")
    spawn(fold_older_messages(session_id), "chat summary")
    spawn(maybe_retitle(session_id), "chat title")

    # Production trace persistence (sampled, de-identified)
    if orchestration:
        await _maybe_persist_trace(session_id, orchestration)

    # Fire-and-forget safety audit (never blocks the user)
    spawn(_audit_and_score(session_id, user_id, user_message, agent_message))


@router.websocket("/ws/{session_id}")
async def websocket_chat(websocket: WebSocket, session_id: str):
    """
    WebSocket endpoint for real-time chat
    
    Connect with: ws://localhost:8000/api/v1/chat/ws/{session_id}?ticket=<POST /auth/ws-ticket>
    """
    user_id = redeem_ws_ticket(websocket.query_params.get("ticket"))
    if not user_id:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    # Verify the user still exists and is active.
    user = await get_user_by_id(user_id)
    if not user or not user.get("is_active", True):
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    # Verify session belongs to user
    session = await get_session(session_id)
    if not session or session["user_id"] != user_id:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return
    
    # Accept connection
    await manager.connect(websocket, user_id)
    
    # Send welcome message
    await manager.send_personal_message(
        {
            "type": "connection",
            "message": "Connected to Psychology Agent",
            "session_id": session_id,
            # Lets a reconnecting client restore the clinician-handoff state.
            "human_controlled": bool(session.get("human_controlled")),
        },
        user_id
    )
    
    try:
        while True:
            # Receive + validate exactly like the REST ChatMessageRequest (1-5000 chars,
            # a string, a JSON object). Bad input gets an error frame, not a dead socket.
            try:
                data = await websocket.receive_json()
                user_message = ChatMessageRequest.model_validate(data).content
            except (ValueError, KeyError, ValidationError):
                await manager.send_personal_message(
                    {"type": "error", "message": "Messages must be text between 1 and 5000 characters.",
                     "session_id": session_id, "unsaved": True},
                    user_id,
                )
                continue

            # Abuse guard — before anything is saved or relayed.
            if not chat_limiter.allow(user_id):
                await manager.send_personal_message(
                    {"type": "error", "message": "You’re sending messages very quickly — give it a moment.",
                     "session_id": session_id, "unsaved": True},
                    user_id,
                )
                continue

            # One failed turn (e.g. an LLM outage) must not kill the socket.
            try:
                async with _turn_lock(user_id):
                    await _ws_turn(session_id, user_id, user_message)
            except WebSocketDisconnect:
                raise
            except Exception as e:  # noqa: BLE001
                print(f"⚠ WS turn failed for session {session_id}: {e}")
                await manager.send_personal_message(
                    {"type": "error", "message": _trouble_message(user_message), "session_id": session_id},
                    user_id,
                )

    except WebSocketDisconnect:
        manager.disconnect(websocket, user_id)
        print(f"User {user_id} disconnected from session {session_id}")
        # Post-session CTRS scoring (>=4 turns only).
        try:
            from app.services.chat import get_session_turn_count
            tc = await get_session_turn_count(session_id)
            if tc >= 4:
                # Await directly: create_task on disconnect leaves only a weak
                # GC reference — the handler returns before the task runs.
                await _audit_and_score(
                    session_id, user_id,
                    user_message="[session end]",
                    agent_message="[session end]",
                    run_ctrs=True,
                    turn_count=tc,
                )
        except Exception as e:
            print(f"⚠ post-session tasks skipped: {e}")

    except Exception as e:
        # A tab closed mid-handshake (page nav / StrictMode double mount) is not an error.
        if "not connected" not in str(e):
            print(f"WebSocket error: {e}")
        manager.disconnect(websocket, user_id)


_MAX_AUDIO_BYTES = 10 * 1024 * 1024
_voice_clients: dict = {}  # one HTTP client per event loop: a new TLS handshake per chunk costs 0.2-1.9 s


def _voice_http() -> httpx.AsyncClient:
    loop = id(asyncio.get_running_loop())
    client = _voice_clients.get(loop)
    if client is None or client.is_closed:
        client = _voice_clients[loop] = httpx.AsyncClient(timeout=30.0)
    return client


@router.post("/transcribe")
async def transcribe_audio(
    file: UploadFile = File(...),
    current_user: dict = Depends(get_current_user),
):
    """Transcribe voice audio to text via Groq Whisper (whisper-large-v3-turbo).

    Accepts WebM/OGG/WAV from the browser MediaRecorder. Returns {"text": "..."}.
    Uses the same GROQ_API_KEYS pool as the brain — no new credentials needed.
    """
    # Per user, not per IP: behind a proxy/NAT many members share one address.
    if not transcribe_limiter.allow(current_user["id"]):
        raise HTTPException(status_code=429, detail="Too many transcriptions — try again in a moment.")
    # ponytail: Starlette has already spooled the upload to disk by now; this caps
    # what we hold in memory and forward to Groq. Front with a proxy body limit if needed.
    audio_bytes = await file.read(_MAX_AUDIO_BYTES + 1)
    if len(audio_bytes) > _MAX_AUDIO_BYTES:
        raise HTTPException(status_code=413, detail="Audio file too large (max 10 MB)")
    if not audio_bytes:
        raise HTTPException(status_code=400, detail="Empty audio file")

    # Same key pool as the brain (comma list, single key, or numbered GROQ_API_KEY_N).
    from core.config import settings as _brain_settings
    keys = list(_brain_settings.groq_keys)
    if not keys:
        raise HTTPException(status_code=503, detail="Speech transcription is not configured (no GROQ_API_KEY)")

    content_type = file.content_type or "audio/webm"
    fname = file.filename or "audio.webm"

    client = _voice_http()
    if True:
        for key in keys:
            try:
                resp = await client.post(
                    "https://api.groq.com/openai/v1/audio/transcriptions",
                    headers={"Authorization": f"Bearer {key}"},
                    files={"file": (fname, audio_bytes, content_type)},
                    data={"model": "whisper-large-v3-turbo", "response_format": "json"},
                )
                if resp.status_code == 429:
                    continue  # rate-limited — try next key
                if resp.status_code in (400, 413, 415, 422):
                    # The audio itself is the problem: the next key would say the same.
                    raise HTTPException(status_code=400, detail="I couldn't read that recording. Please try again.")
                resp.raise_for_status()
                text = resp.json().get("text", "").strip()
                # Whisper turns noise into "." / "..." — nothing a person said.
                if not any(c.isalnum() for c in text):
                    text = ""
                return {"text": text}
            except HTTPException:
                raise
            except httpx.HTTPStatusError:
                continue
            except Exception as e:
                print(f"⚠ transcription error with key: {e}")
                continue

    raise HTTPException(status_code=503, detail="Transcription failed — all Groq keys busy or erroring")


# Orpheus vocal direction per detected mood: the reply is delivered the way a caring
# person would say it — gentle when they're low, calm when they're anxious or angry,
# brighter when they're doing well.
_TTS_DIRECTION = {
    "sad": "[warm] [gently]", "lonely": "[warm] [gently]", "overwhelmed": "[warm] [gently]",
    "anxious": "[calm] [softly]", "angry": "[calm]", "confused": "[calm] [friendly]",
    "happy": "[cheerful]", "hopeful": "[warm] [cheerful]", "content": "[friendly]",
}
_TTS_MODEL = "canopylabs/orpheus-v1-english"
# Keys whose Groq org hasn't accepted the Orpheus terms (or otherwise refuse it):
# skipped for a while so each chunk doesn't pay a failed round trip per bad key first.
_TTS_BAD_KEYS: dict = {}  # key -> monotonic time it last failed
_TTS_BAD_KEY_TTL = 600.0  # retry after 10 min, so newly accepted terms get picked up
_TTS_MAX_CHARS = 200  # Orpheus input cap


class SpeakRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=_TTS_MAX_CHARS)
    mood: Optional[str] = None


@router.post("/speak")
async def speak_text(
    body: SpeakRequest,
    current_user: dict = Depends(get_current_user),
):
    """Expressive TTS for one sentence-chunk of Aria's reply (Groq Orpheus, WAV).

    The client splits a reply into <=200-char chunks and plays them in order; on any
    error here it falls back to the browser's own voice.
    """
    if not speak_limiter.allow(current_user["id"]):
        raise HTTPException(status_code=429, detail="Too many speech requests — try again in a moment.")
    # Same key pool as the brain (comma list, single key, or numbered GROQ_API_KEY_N).
    from core.config import settings as _brain_settings
    keys = list(_brain_settings.groq_keys)
    if not keys:
        raise HTTPException(status_code=503, detail="Speech is not configured (no GROQ_API_KEY)")
    random.shuffle(keys)  # spread chunks of one reply across the pool
    now = time.monotonic()
    keys.sort(key=lambda k: now - _TTS_BAD_KEYS.get(k, -1e9) < _TTS_BAD_KEY_TTL)  # good keys first

    direction = _TTS_DIRECTION.get((body.mood or "").lower(), "[friendly]")
    payload = {
        "model": _TTS_MODEL,
        "voice": os.environ.get("TTS_VOICE", "hannah"),
        # Directions count toward the cap; trim the text rather than lose the delivery.
        "input": f"{direction} {body.text}"[:_TTS_MAX_CHARS],
        "response_format": "wav",
    }
    last = 503
    client = _voice_http()
    if True:
        for key in keys:
            try:
                resp = await client.post(
                    "https://api.groq.com/openai/v1/audio/speech",
                    headers={"Authorization": f"Bearer {key}"}, json=payload, timeout=20.0,
                )
            except httpx.HTTPError as e:
                print(f"⚠ tts error with key: {e}")
                continue
            if resp.status_code == 200:
                _TTS_BAD_KEYS.pop(key, None)
                return Response(content=resp.content, media_type="audio/wav")
            last = resp.status_code
            if resp.status_code != 429:
                _TTS_BAD_KEYS[key] = time.monotonic()
                # e.g. model_terms_required: the same for every key on that account
                print(f"⚠ tts {resp.status_code}: {resp.text[:160]}")
    # 501 tells the client expressive TTS isn't available, so it stops asking this visit.
    raise HTTPException(status_code=503 if last == 429 else 501, detail="Expressive voice unavailable")


@router.get("/test")
async def test_chat():
    """Test chat endpoint"""
    return {
        "message": "Chat API is working!",
        "endpoints": {
            "create_session": "/api/v1/chat/sessions (POST, requires auth)",
            "get_sessions": "/api/v1/chat/sessions (GET, requires auth)",
            "get_history": "/api/v1/chat/sessions/{session_id}/history (GET, requires auth)",
            "websocket": "ws://localhost:8000/api/v1/chat/ws/{session_id}?ticket=TICKET (POST /api/v1/auth/ws-ticket)"
        }
    }


