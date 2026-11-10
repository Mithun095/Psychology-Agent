"""
Profile Card service.

Maintains a per-user rolling Profile Card. Every turn merges the cheap deterministic
signals (mood trend, issue categories, current risk). The narrative fields (rolling
summary, key facts) need an LLM, so turns are queued in `card_pending` and folded in
as a batch: after CARD_REFRESH_TURNS turns, after CARD_REFRESH_SECONDS with at least two
waiting, on a user's very first turn, or when they open a new chat (flush_card). Sharing is consent-gated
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
# Narrative refresh cadence (one LLM call per batch instead of per turn).
CARD_REFRESH_TURNS = 5
CARD_REFRESH_SECONDS = 120
_PENDING_CAP = 8  # never feed the updater more than this many queued turns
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


def _is_substance(category: str) -> bool:
    c = str(category).lower()
    return any(w in c for w in ("substance", "alcohol", "drug"))


def _card_refresh_due(card: dict, pending: List[dict], now: datetime) -> bool:
    """Whether the queued turns should be folded into the narrative now."""
    if not pending:
        return False
    if not (card.get("rolling_summary") or "").strip():
        return True  # first card: give the next chat something to remember
    if len(pending) >= CARD_REFRESH_TURNS:
        return True
    last = card.get("narrative_updated_at") or card.get("updated_at") or card.get("created_at")
    stale = not isinstance(last, datetime) or (now - last).total_seconds() >= CARD_REFRESH_SECONDS
    return len(pending) >= 2 and stale


async def _fold_pending(user_id: str, card: dict, pending: List[dict]) -> dict:
    """One Profile Updater call over the queued turns; returns the narrative fields."""
    try:
        return await refresh_profile_narrative(
            card.get("rolling_summary", ""), card.get("key_facts", []), pending, card.get("facts", []),
        )
    except Exception as e:  # noqa: BLE001
        print(f"⚠ profile narrative refresh skipped: {e}")
        return {}


async def flush_card(user_id: str) -> None:
    """Fold any queued turns into the card now (e.g. when the user opens a new chat)."""
    async with _profile_lock(user_id):
        doc = await get_collection("card_pending").find_one({"user_id": user_id})
        pending = (doc or {}).get("turns") or []
        if not pending:
            return
        card = await get_or_create_profile(user_id)
        narrative = await _fold_pending(user_id, card, pending)
        if not narrative:
            return
        now = datetime.utcnow()
        await get_collection("profiles").update_one({"user_id": user_id}, {"$set": {
            **narrative, "narrative_updated_at": now, "updated_at": now}})
        await get_collection("card_pending").update_one({"user_id": user_id}, {"$set": {"turns": []}})


async def _update_profile_after_turn(
    user_id: str,
    user_message: str,
    assistant_message: str,
    brain_result: dict,
) -> dict:
    profiles = get_collection("profiles")
    current = await get_or_create_profile(user_id)
    now = datetime.utcnow()

    analysis = (brain_result.get("analysis") or {})
    signals = analysis.get("signals", {})
    mood = brain_result.get("mood") or signals.get("mood", "neutral")
    valence = float(signals.get("mood_valence", 0.0) or 0.0)
    crisis = brain_result.get("crisis_level") or "none"
    # "I'm safe right now" right after suicidal thoughts must not reset the risk chip to
    # none: while ideation was mentioned within the window, the card stays at least medium.
    if crisis in ("none", "low") and recent_risk_mentions(current, risk_mention_window_days()):
        crisis = "medium"

    # Deterministic merges (every turn, no LLM).
    mood_trend = list(current.get("mood_trend", []))
    mood_trend.append({"mood": mood, "valence": valence, "at": now})
    mood_trend = mood_trend[-_MOOD_TREND_CAP:]
    issue_categories = _merge_categories(
        current.get("issue_categories", []), signals.get("clinical_categories", [])
    )
    # Only substance-use records carry 42 CFR Part 2 consent rules; anything else the model
    # puts here (e.g. suicidal thoughts) is mislabelled, so it's dropped.
    sensitive_categories = _merge_categories(
        [c for c in current.get("sensitive_categories", []) if _is_substance(c)],
        ["substance-use" for c in signals.get("sensitive_categories", []) if _is_substance(c)],
    )

    # Queue this exchange for the narrative (kept OFF the card doc, which can be shared).
    pending_col = get_collection("card_pending")
    doc = await pending_col.find_one_and_update(
        {"user_id": user_id},
        {"$push": {"turns": {"$each": [{"user": user_message, "assistant": assistant_message,
                                         "summary": signals.get("summary", ""), "at": now}],
                             "$slice": -_PENDING_CAP}}},
        upsert=True, return_document=ReturnDocument.AFTER,
    )
    pending = doc.get("turns") or []
    narrative: dict = {}
    if _card_refresh_due(current, pending, now):
        narrative = await _fold_pending(user_id, current, pending)
        if narrative:
            narrative["narrative_updated_at"] = now
            await pending_col.update_one({"user_id": user_id}, {"$set": {"turns": []}})

    update = {
        **narrative,
        "current_risk": crisis,
        "mood_trend": mood_trend,
        "issue_categories": issue_categories,
        "sensitive_categories": sensitive_categories,
        "updated_at": now,
    }
    await profiles.update_one(
        {"user_id": user_id},
        {"$set": update, "$inc": {"turn_count": 1}},
    )
    return _clean(await profiles.find_one({"user_id": user_id}))
