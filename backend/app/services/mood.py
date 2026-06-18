"""Mood journal service — log and read a user's self-reported check-ins."""

from typing import List

from app.models.mood_log import MoodLogModel, MOOD_VALENCE
from app.utils.database import get_collection


def _clean(doc: dict) -> dict:
    doc = dict(doc)
    if "_id" in doc:
        doc["id"] = str(doc.pop("_id"))
    return doc


async def log_mood(user_id: str, mood: str, note: str = "") -> dict:
    """Record a mood check-in (valence derived from the mood label)."""
    mood = (mood or "neutral").strip().lower()
    entry = MoodLogModel(
        user_id=user_id,
        mood=mood,
        valence=MOOD_VALENCE.get(mood, 0.0),
        note=note.strip()[:500],
    )
    logs = get_collection("mood_logs")
    res = await logs.insert_one(entry.model_dump(by_alias=True))
    return _clean(await logs.find_one({"_id": res.inserted_id}))


async def list_moods(user_id: str, limit: int = 30) -> List[dict]:
    """Most recent check-ins first."""
    cursor = get_collection("mood_logs").find({"user_id": user_id}).sort("at", -1).limit(limit)
    return [_clean(x) for x in await cursor.to_list(length=limit)]
