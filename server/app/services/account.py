"""
Account service — full data deletion ("right to be forgotten").

Removes the user and every record tied to them across collections. Best-effort and
idempotent; returns a per-collection count of what was deleted.
"""

from bson import ObjectId

from app.services.brain import delete_user_memories
from app.services.escalation import release_professional
from app.utils.database import get_collection
from app.utils.websocket import manager


async def delete_user_data(user_id: str) -> dict:
    """Delete the account and all associated data. Returns deletion counts."""
    counts: dict = {}

    # Cut off live sockets first: an open chat WebSocket would otherwise keep writing
    # messages and re-create the profile after we delete them.
    await manager.drop_user(user_id)

    # If they're a professional, hand any sessions they hold back to the bot first.
    await release_professional(user_id)

    # Sessions + everything keyed by session (messages, LLM audit rows, traces).
    sessions = get_collection("sessions")
    session_ids = [s["session_id"] async for s in sessions.find({"user_id": user_id}, {"session_id": 1})]
    if session_ids:
        for name in ("messages", "audit_logs", "production_traces", "risk_evidence"):
            counts[name] = (await get_collection(name).delete_many({"session_id": {"$in": session_ids}})).deleted_count
    counts["sessions"] = (await sessions.delete_many({"user_id": user_id})).deleted_count

    counts["profiles"] = (await get_collection("profiles").delete_many({"user_id": user_id})).deleted_count
    counts["mood_logs"] = (await get_collection("mood_logs").delete_many({"user_id": user_id})).deleted_count
    for name in ("escalations", "screener_results", "safety_plans", "skill_practices",
                 "safety_violations", "ctrs_scores", "push_subscriptions", "card_pending", "credentials",
                 "care_notes"):
        counts[name] = (await get_collection(name).delete_many({"user_id": user_id})).deleted_count
    counts["share_tokens"] = (await get_collection("share_tokens").delete_many({"owner_user_id": user_id})).deleted_count
    counts["access_logs"] = (await get_collection("access_logs").delete_many({"owner_user_id": user_id})).deleted_count
    counts["consents"] = (await get_collection("consents").delete_many(
        {"$or": [{"owner_user_id": user_id}, {"professional_id": user_id}]}
    )).deleted_count
    counts["appointments"] = (await get_collection("appointments").delete_many(
        {"$or": [{"user_id": user_id}, {"professional_id": user_id}]}
    )).deleted_count

    # Memory summaries live in Pinecone, not Mongo. A failure is reported (-1), not
    # hidden, so the caller can tell deletion didn't fully complete.
    try:
        counts["memories"] = await delete_user_memories(user_id)
    except Exception as e:  # noqa: BLE001
        print(f"⚠ memory deletion failed for {user_id}: {e}")
        counts["memories"] = -1

    try:
        counts["user"] = (await get_collection("users").delete_one({"_id": ObjectId(user_id)})).deleted_count
    except Exception:
        counts["user"] = 0

    return {"deleted": True, "counts": counts}
