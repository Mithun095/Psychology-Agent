"""
Stanley-Brown Safety Plan service.

CRUD + versioning for the 6-step personalised safety plan. One active plan per user
at a time; updating creates a new version (the old one is deactivated but kept for
audit/history). The active plan is surfaceable on the Profile Card and in the
clinician dashboard (with consent).

Reference: https://sprc.org/resources/stanley-brown-safety-plan/
"""

from datetime import datetime
from typing import Dict, List, Optional

from app.models.safety_plan import SafetyPlanModel, SafetyPlanStep
from app.utils.database import get_collection


# The canonical 6 steps of the Stanley-Brown Safety Plan.
SAFETY_PLAN_STEPS: List[Dict] = [
    {
        "step_number": 1,
        "title": "Warning signs",
        "description": "Thoughts, images, moods, situations, or behaviours that tell me a crisis may be developing.",
        "prompt": "What are the thoughts, feelings, or situations that tell you things are getting really hard?",
        "examples": ["Feeling hopeless about the future", "Withdrawing from friends", "Not sleeping for days"],
    },
    {
        "step_number": 2,
        "title": "Internal coping strategies",
        "description": "Things I can do on my own to take my mind off problems without contacting another person.",
        "prompt": "What are things you can do on your own to help yourself feel a little better?",
        "examples": ["Go for a walk", "Listen to calming music", "Box breathing exercise", "Journal"],
    },
    {
        "step_number": 3,
        "title": "People and social settings that provide distraction",
        "description": "People and places that help take my mind off things (I don't need to tell them what's going on).",
        "prompt": "Who are the people or places that help distract you, even if you don't tell them what's happening?",
        "examples": ["Coffee shop", "Call a friend to chat about normal things", "Visit the library"],
    },
    {
        "step_number": 4,
        "title": "People I can ask for help",
        "description": "People I trust enough to tell that I'm struggling — family, friends, or others.",
        "prompt": "Who are the people you trust enough to reach out to when you're struggling?",
        "examples": ["Mom", "Best friend", "Therapist", "Mentor"],
    },
    {
        "step_number": 5,
        "title": "Professionals and agencies I can contact during a crisis",
        "description": "Professional resources I can reach in a crisis — therapists, hotlines, emergency services.",
        "prompt": "What professionals or crisis lines could you contact if things feel really urgent?",
        "examples": ["My therapist: Dr. ___", "Crisis helpline", "Hospital emergency"],
    },
    {
        "step_number": 6,
        "title": "Making the environment safe",
        "description": "Steps to reduce access to means — putting time and distance between myself and things that could cause harm.",
        "prompt": "What steps could you take to make your environment safer when things feel overwhelming?",
        "examples": ["Ask a trusted person to hold onto medications", "Remove or lock away items", "Stay at a friend's place"],
    },
]


def get_plan_template() -> List[Dict]:
    """Return the 6-step template for the frontend to render the builder."""
    return SAFETY_PLAN_STEPS


async def get_active_plan(user_id: str) -> Optional[Dict]:
    """Return the user's active safety plan (or None)."""
    doc = await get_collection("safety_plans").find_one(
        {"user_id": user_id, "is_active": True}
    )
    if doc:
        doc["id"] = str(doc.pop("_id"))
    return doc


async def get_plan_history(user_id: str, limit: int = 20) -> List[Dict]:
    """Return all versions of the user's safety plan (newest first)."""
    cursor = (
        get_collection("safety_plans")
        .find({"user_id": user_id})
        .sort("created_at", -1)
        .limit(limit)
    )
    out = []
    for doc in await cursor.to_list(length=limit):
        doc["id"] = str(doc.pop("_id"))
        out.append(doc)
    return out


async def save_plan(user_id: str, steps: List[Dict]) -> Dict:
    """Save (create or update) the user's safety plan.

    If an active plan exists, it is deactivated and a new version is created.
    """
    col = get_collection("safety_plans")

    # Validate steps
    plan_steps = []
    for s in steps:
        step = SafetyPlanStep(
            step_number=s.get("step_number", 0),
            title=s.get("title", ""),
            items=[item for item in s.get("items", []) if isinstance(item, str) and item.strip()],
        )
        plan_steps.append(step)

    # Determine version
    existing = await col.find_one(
        {"user_id": user_id, "is_active": True},
        {"version": 1},
    )
    version = (existing.get("version", 0) + 1) if existing else 1

    # Deactivate old plan
    if existing:
        await col.update_one(
            {"_id": existing["_id"]},
            {"$set": {"is_active": False, "updated_at": datetime.utcnow()}},
        )

    # Create new plan
    plan = SafetyPlanModel(
        user_id=user_id,
        steps=plan_steps,
        is_active=True,
        version=version,
    )
    result = await col.insert_one(plan.model_dump(by_alias=True))

    # Return the saved plan
    doc = await col.find_one({"_id": result.inserted_id})
    doc["id"] = str(doc.pop("_id"))
    return doc


async def delete_plan(user_id: str) -> bool:
    """Deactivate the user's active safety plan (soft delete — keeps history)."""
    result = await get_collection("safety_plans").update_one(
        {"user_id": user_id, "is_active": True},
        {"$set": {"is_active": False, "updated_at": datetime.utcnow()}},
    )
    return result.modified_count > 0
