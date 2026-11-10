"""
Profile Card service.

Maintains a per-user rolling Profile Card. Each turn we merge deterministic signals
(mood trend, issue categories, current risk) and run the Profile Updater agent to
refresh the narrative fields (rolling summary + key facts). Sharing is consent-gated
elsewhere — this service only reads/writes the card.
"""

import asyncio
import weakref
from datetime import datetime, timedelta
from typing import Dict, List, Optional

from pymongo import ReturnDocument

from app.models.profile import ProfileModel
from app.services.brain import refresh_profile_narrative, normalize_region, default_region, risk_mention_window_days
from app.utils.database import get_collection

_MOOD_TREND_CAP = 50
_ISSUE_CAP = 25

# Serialises the read-modify-write in update_profile_after_turn per user, so two
# overlapping turns can't drop each other's mood points/facts.
# ponytail: in-process locks — single-process ceiling (use $push/$inc or a Mongo
# version field if we scale out). Weak values (as chat._turn_lock): an idle user's
# lock is freed, so a long-running instance doesn't keep one per user ever seen.
_profile_locks: "weakref.WeakValueDictionary[str, asyncio.Lock]" = weakref.WeakValueDictionary()


def _profile_lock(user_id: str) -> asyncio.Lock:
    lock = _profile_locks.get(user_id)
    if lock is None:
        lock = _profile_locks[user_id] = asyncio.Lock()
    return lock


def _clean(profile: dict) -> dict:
    """Normalise a Mongo profile doc for API return."""
    profile = dict(profile)
    if "_id" in profile:
        profile["id"] = str(profile.pop("_id"))
    return profile


async def get_profile(user_id: str) -> Optional[dict]:
    """Return the user's profile card, or None if it doesn't exist yet."""
    doc = await get_collection("profiles").find_one({"user_id": user_id})
    return _clean(doc) if doc else None


def recent_risk_mentions(profile: Optional[dict], window_days: int) -> int:
    """Active suicidal-ideation turns on the Profile Card within the rolling window."""
    cutoff = datetime.utcnow() - timedelta(days=window_days)
    return sum(1 for t in (profile or {}).get("risk_mentions") or [] if isinstance(t, datetime) and t >= cutoff)


async def record_risk_mention(user_id: str) -> None:
    """Remember one suicidal-ideation turn (drives graduated escalation on later turns)."""
    await get_or_create_profile(user_id)
    await get_collection("profiles").update_one(
        {"user_id": user_id},
        {"$push": {"risk_mentions": {"$each": [datetime.utcnow()], "$slice": -50}}},
    )


async def get_or_create_profile(user_id: str) -> dict:
    """Return the user's profile card, creating an empty one if needed."""
    # One atomic upsert: concurrent first calls can't race into a DuplicateKeyError.
    doc = await get_collection("profiles").find_one_and_update(
        {"user_id": user_id},
        {"$setOnInsert": ProfileModel(user_id=user_id).model_dump(by_alias=True)},
        upsert=True,
        return_document=ReturnDocument.AFTER,
    )
    return _clean(doc)


async def _resolve_region_for_user(user_id: str) -> str:
    """The user's saved crisis-resource region, else the server default."""
    doc = await get_collection("profiles").find_one({"user_id": user_id})
    raw = (doc or {}).get("region")
    return normalize_region(raw) if raw else default_region()


async def set_region(user_id: str, region: str) -> dict:
    """Set the user's crisis-resource region (normalised to a canonical key).

    Drives which hotline numbers the crisis flow surfaces. Creates the card if
    needed so the override sticks even before the first chat turn.
    """
    await get_or_create_profile(user_id)
    profiles = get_collection("profiles")
    await profiles.update_one(
        {"user_id": user_id},
        {"$set": {"region": normalize_region(region), "updated_at": datetime.utcnow()}},
    )
    return _clean(await profiles.find_one({"user_id": user_id}))


def _merge_categories(existing: List[str], new: List[str]) -> List[str]:
    out = list(existing)
    for c in new:
        c = (c or "").strip().lower()
        if c and c not in out:
            out.append(c)
    return out[-_ISSUE_CAP:]


async def update_profile_after_turn(
    user_id: str,
    user_message: str,
    assistant_message: str,
    brain_result: dict,
) -> dict:
    """Fold one chat turn into the user's Profile Card. Best-effort, never raises."""
    async with _profile_lock(user_id):
        return await _update_profile_after_turn(user_id, user_message, assistant_message, brain_result)


async def _update_profile_after_turn(
    user_id: str,
    user_message: str,
    assistant_message: str,
    brain_result: dict,
) -> dict:
    profiles = get_collection("profiles")
    current = await get_or_create_profile(user_id)

    analysis = (brain_result.get("analysis") or {})
    signals = analysis.get("signals", {})
    mood = brain_result.get("mood") or signals.get("mood", "neutral")
    valence = float(signals.get("mood_valence", 0.0) or 0.0)
    crisis = brain_result.get("crisis_level") or "none"
    # "I'm safe right now" right after suicidal thoughts must not reset the risk chip to
    # none: while ideation was mentioned within the window, the card stays at least medium.
    if crisis in ("none", "low") and recent_risk_mentions(current, risk_mention_window_days()):
        crisis = "medium"
    turn_summary = signals.get("summary", "")

    # Deterministic merges.
    mood_trend = list(current.get("mood_trend", []))
    mood_trend.append({"mood": mood, "valence": valence, "at": datetime.utcnow()})
    mood_trend = mood_trend[-_MOOD_TREND_CAP:]
    issue_categories = _merge_categories(
        current.get("issue_categories", []), signals.get("clinical_categories", [])
    )
    sensitive_categories = _merge_categories(
        current.get("sensitive_categories", []), signals.get("sensitive_categories", [])
    )

    # Narrative refresh via the Profile Updater agent (fails safe to old values).
    try:
        narrative = await refresh_profile_narrative(
            current.get("rolling_summary", ""),
            current.get("key_facts", []),
            user_message,
            assistant_message,
            turn_summary,
            current.get("facts", []),
        )
    except Exception as e:  # noqa: BLE001
        print(f"⚠ profile narrative refresh skipped: {e}")
        narrative = {
            "rolling_summary": current.get("rolling_summary", ""),
            "key_facts": current.get("key_facts", []),
            "facts": current.get("facts", []),
        }

    update = {
        "rolling_summary": narrative["rolling_summary"],
        "key_facts": narrative["key_facts"],
        "facts": narrative["facts"],
        "current_risk": crisis,
        "mood_trend": mood_trend,
        "issue_categories": issue_categories,
        "sensitive_categories": sensitive_categories,
        "updated_at": datetime.utcnow(),
    }
    await profiles.update_one(
        {"user_id": user_id},
        {"$set": update, "$inc": {"turn_count": 1}},
    )
    return _clean(await profiles.find_one({"user_id": user_id}))
