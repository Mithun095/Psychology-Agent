"""
Chat Service
Handles chat sessions, messages, and conversation management

Author: Vignesh (Backend Developer)
"""

import asyncio
import weakref
from datetime import datetime
from typing import List, Optional
import uuid

from app.models.session import SessionModel
from app.models.message import MessageModel
from app.utils.database import get_collection


async def create_session(user_id: str) -> SessionModel:
    """Create a new chat session"""
    sessions_collection = get_collection("sessions")
    
    # Generate unique session ID
    session_id = f"session_{uuid.uuid4().hex[:16]}"
    
    # Create new session
    new_session = SessionModel(
        session_id=session_id,
        user_id=user_id
    )
    
    # Insert into database
    await sessions_collection.insert_one(new_session.model_dump(by_alias=True))
    
    return new_session


def _snippet(text: str, n: int) -> str:
    """One-line preview: whitespace collapsed, cut at a word boundary."""
    text = " ".join((text or "").split())
    if len(text) <= n:
        return text
    cut = text[:n].rsplit(" ", 1)[0] or text[:n]
    return cut + "…"


async def get_user_sessions(user_id: str, limit: int = 10, non_empty: bool = False) -> List[dict]:
    """The user's chat sessions, newest first.

    non_empty=True is the "Your chats" list: only conversations that have messages,
    ordered by most recent activity, each with a title (its first message) and preview.
    """
    sessions_collection = get_collection("sessions")
    query: dict = {"user_id": user_id}
    if non_empty:
        query["message_count"] = {"$gt": 0}
    order = "updated_at" if non_empty else "created_at"
    sessions = await sessions_collection.find(query).sort(order, -1).limit(limit).to_list(length=limit)

    for session in sessions:
        session["id"] = str(session.pop("_id"))
        if non_empty and not session.get("title"):
            # Chats from before titles existed: derive once from the first message, then keep.
            first = await get_collection("messages").find_one(
                {"session_id": session["session_id"], "sender_type": "user"}, sort=[("created_at", 1)])
            if first:
                session["title"] = _snippet(first.get("content", ""), 60)
                await sessions_collection.update_one(
                    {"session_id": session["session_id"]}, {"$set": {"title": session["title"]}})
    return sessions


async def get_session(session_id: str) -> Optional[dict]:
    """Get session by ID"""
    sessions_collection = get_collection("sessions")
    
    session = await sessions_collection.find_one({"session_id": session_id})
    
    if session:
        session["id"] = str(session["_id"])
        del session["_id"]
    
    return session


async def save_message(
    session_id: str,
    sender_type: str,
    content: str,
    metadata: Optional[dict] = None
) -> MessageModel:
    """Save a message to the database"""
    messages_collection = get_collection("messages")
    sessions_collection = get_collection("sessions")
    
    # Create message
    new_message = MessageModel(
        session_id=session_id,
        sender_type=sender_type,
        content=content,
        metadata=metadata
    )
    
    # Insert into database
    await messages_collection.insert_one(new_message.model_dump(by_alias=True))
    
    # Session list bookkeeping: count, activity time, preview, and (once) a title.
    await sessions_collection.update_one(
        {"session_id": session_id},
        {
            "$inc": {"message_count": 1},
            "$set": {"updated_at": datetime.utcnow(), "last_preview": _snippet(content, 120)},
        }
    )
    if sender_type == "user":
        await sessions_collection.update_one(
            {"session_id": session_id, "title": {"$in": [None, ""]}},
            {"$set": {"title": _snippet(content, 60)}},
        )

    return new_message


async def get_session_messages(session_id: str, limit: int = 100) -> List[dict]:
    """Get the most recent `limit` messages for a session, oldest first."""
    messages_collection = get_collection("messages")
    
    # Newest N, then flip to chronological (an ascending sort + limit returns the OLDEST N).
    cursor = messages_collection.find(
        {"session_id": session_id}
    ).sort([("created_at", -1), ("_id", -1)]).limit(limit)
    
    messages = (await cursor.to_list(length=limit))[::-1]
    
    # Convert ObjectId to string
    for message in messages:
        message["id"] = str(message["_id"])
        del message["_id"]
    
    return messages


async def set_session_risk(session_id: str, session_risk: dict) -> None:
    """Keep this chat's disclosed self-harm history and peak risk for its later turns."""
    if session_risk:
        await get_collection("sessions").update_one(
            {"session_id": session_id}, {"$set": {"session_risk": session_risk}})


async def mark_crisis_detected(session_id: str):
    """Mark session as having crisis detected"""
    sessions_collection = get_collection("sessions")
    
    await sessions_collection.update_one(
        {"session_id": session_id},
        {"$set": {"crisis_detected": True, "updated_at": datetime.utcnow()}}
    )


async def mark_escalated(session_id: str):
    """Mark session as escalated to professional"""
    sessions_collection = get_collection("sessions")
    
    await sessions_collection.update_one(
        {"session_id": session_id},
        {
            "$set": {
                "escalated_to_professional": True,
                "updated_at": datetime.utcnow()
            }
        }
    )


async def end_session(session_id: str):
    """End a chat session"""
    sessions_collection = get_collection("sessions")

    await sessions_collection.update_one(
        {"session_id": session_id},
        {
            "$set": {
                "is_active": False,
                "ended_at": datetime.utcnow(),
                "updated_at": datetime.utcnow()
            }
        }
    )


async def get_session_turn_count(session_id: str) -> int:
    """Return the number of messages in a session (user + agent combined)."""
    messages_collection = get_collection("messages")
    return await messages_collection.count_documents({"session_id": session_id})




# Long chats: the brain sees the last CONTEXT_RECENT messages word for word; older ones are
# folded into sessions.context_summary, SUMMARY_BATCH at a time, in the background.
CONTEXT_RECENT = 14
SUMMARY_BATCH = 8
# ponytail: in-process per-session locks (single instance); weak values free idle ones.
_summary_locks: "weakref.WeakValueDictionary[str, asyncio.Lock]" = weakref.WeakValueDictionary()


async def fold_older_messages(session_id: str) -> None:
    """Summarise messages that have scrolled out of the verbatim window. Never raises."""
    from app.services.brain import summarize_chat  # avoid importing the brain at module load

    lock = _summary_locks.get(session_id)
    if lock is None:
        lock = _summary_locks[session_id] = asyncio.Lock()
    async with lock:
        sessions = get_collection("sessions")
        session = await sessions.find_one({"session_id": session_id})
        if not session:
            return
        upto = int(session.get("summary_upto", 0) or 0)
        total = await get_collection("messages").count_documents({"session_id": session_id})
        fold = total - CONTEXT_RECENT - upto
        if fold < SUMMARY_BATCH:
            return
        older = await get_collection("messages").find({"session_id": session_id}) \
            .sort([("created_at", 1), ("_id", 1)]).skip(upto).limit(fold).to_list(length=fold)
        summary = await summarize_chat(session.get("context_summary", ""),
                                       [{"role": m["sender_type"], "content": m["content"]} for m in older])
        if summary and summary != session.get("context_summary", ""):
            await sessions.update_one({"session_id": session_id},
                                      {"$set": {"context_summary": summary, "summary_upto": upto + len(older)}})


# --- titles, rename, delete ("Your chats") -------------------------------------------------
RETITLE_AT = (3, 8)  # user messages after which an AI title replaces/refreshes the first-message one


async def maybe_retitle(session_id: str) -> None:
    """Give the chat a proper title after its 3rd and 8th message (never after a manual rename)."""
    from app.services.brain import make_chat_title

    sessions = get_collection("sessions")
    session = await sessions.find_one({"session_id": session_id})
    if not session or session.get("title_custom"):
        return
    n = await get_collection("messages").count_documents({"session_id": session_id, "sender_type": "user"})
    if n not in RETITLE_AT or session.get("titled_at") == n:
        return
    msgs = await get_collection("messages").find({"session_id": session_id}) \
        .sort([("created_at", 1), ("_id", 1)]).limit(16).to_list(length=16)
    title = await make_chat_title([{"role": m["sender_type"], "content": m["content"]} for m in msgs])
    if title:
        # Re-check: a rename that landed while the title was being written wins.
        await sessions.update_one({"session_id": session_id, "title_custom": {"$ne": True}},
                                  {"$set": {"title": title, "titled_at": n}})


async def rename_session(session_id: str, user_id: str, title: str) -> dict:
    title = " ".join((title or "").split())
    if not 1 <= len(title) <= 80:
        raise ValueError("A title needs 1 to 80 characters.")
    res = await get_collection("sessions").find_one_and_update(
        {"session_id": session_id, "user_id": user_id},
        {"$set": {"title": title, "title_custom": True}}, return_document=True)
    if not res:
        raise LookupError("Chat not found")
    return {"session_id": session_id, "title": title}


async def delete_session(session_id: str, user_id: str) -> dict:
    """Delete one of the user's chats and what was derived from it.

    Not while a clinician is involved (a live takeover or an open/claimed escalation): the
    crisis handoff must not vanish under them. Closed escalation records go with the chat.
    """
    sessions = get_collection("sessions")
    session = await sessions.find_one({"session_id": session_id, "user_id": user_id})
    if not session:
        raise LookupError("Chat not found")
    live = await get_collection("escalations").find_one(
        {"session_id": session_id, "status": {"$in": ["open", "claimed"]}})
    if session.get("human_controlled") or live:
        raise PermissionError("A counsellor is still involved in this chat, so it can't be deleted yet.")
    counts = {}
    for name in ("messages", "audit_logs", "production_traces", "ctrs_scores", "safety_violations", "care_notes"):
        counts[name] = (await get_collection(name).delete_many({"session_id": session_id})).deleted_count
    counts["escalations"] = (await get_collection("escalations").delete_many(
        {"session_id": session_id, "user_id": user_id})).deleted_count
    await get_collection("appointments").update_many({"session_id": session_id}, {"$set": {"session_id": None}})
    await sessions.delete_one({"_id": session["_id"]})
    return {"deleted": True, **counts}
