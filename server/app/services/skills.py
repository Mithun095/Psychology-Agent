"""DBT Skills Coach service — static catalogue passthrough + practice log CRUD."""

import os
import sys
from typing import Dict, List, Optional

from app.models.skill_practice import SkillPracticeModel
from app.utils.database import get_collection

# Make the brain's content catalogue importable, same bridge as app/services/brain.py.
_SERVER_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_BRAIN_DIR = os.path.join(_SERVER_DIR, "brain")
if _BRAIN_DIR not in sys.path:
    sys.path.insert(0, _BRAIN_DIR)

from prompts.dbt_skills import DBT_MODULES  # noqa: E402

_VALID_SKILLS: Dict[str, str] = {
    skill["id"]: module["id"]
    for module in DBT_MODULES
    for skill in module["skills"]
}


def _clean(doc: dict) -> dict:
    doc = dict(doc)
    if "_id" in doc:
        doc["id"] = str(doc.pop("_id"))
    return doc


def get_modules() -> List[Dict]:
    """Full static catalogue for the frontend library page."""
    return DBT_MODULES


def is_valid_skill(module_id: str, skill_id: str) -> bool:
    """True if skill_id exists and belongs to module_id in the catalogue."""
    return _VALID_SKILLS.get(skill_id) == module_id


async def log_practice(user_id: str, module_id: str, skill_id: str, rating: Optional[int]) -> dict:
    """Record a completed skill practice."""
    entry = SkillPracticeModel(user_id=user_id, module_id=module_id, skill_id=skill_id, rating=rating)
    col = get_collection("skill_practices")
    res = await col.insert_one(entry.model_dump(by_alias=True))
    return _clean(await col.find_one({"_id": res.inserted_id}))


async def get_practice_history(user_id: str, limit: int = 50) -> List[dict]:
    """Most recent completions first."""
    cursor = get_collection("skill_practices").find({"user_id": user_id}).sort("completed_at", -1).limit(limit)
    return [_clean(x) for x in await cursor.to_list(length=limit)]
