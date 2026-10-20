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

from core.skills import _SKILL_INDEX  # noqa: E402
from prompts.dbt_skills import DBT_MODULES  # noqa: E402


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
    return _SKILL_INDEX.get(skill_id, {}).get("module_id") == module_id


async def log_practice(
    user_id: str, module_id: str, skill_id: str, rating: Optional[int], message_id: Optional[str] = None
) -> dict:
    """Record a completed skill practice."""
    entry = SkillPracticeModel(
        user_id=user_id, module_id=module_id, skill_id=skill_id, rating=rating, message_id=message_id
    )
    col = get_collection("skill_practices")
    res = await col.insert_one(entry.model_dump(by_alias=True))
    return _clean(await col.find_one({"_id": res.inserted_id}))


async def get_practice_history(user_id: str, limit: int = 50) -> List[dict]:
    """Most recent completions first."""
    cursor = get_collection("skill_practices").find({"user_id": user_id}).sort("completed_at", -1).limit(limit)
    return [_clean(x) for x in await cursor.to_list(length=limit)]


# ---------------------------------------------------------------- outcome report
# Read-only off-policy look at whether suggested skills get rated as helpful.
# Nothing here feeds back into suggest_skill(): raw "did this help?" ratings reward
# whatever feels soothing, so they are reported, never optimised on.

POWER_FLOOR = 30  # ratings per (skill, source) cell before a mean is worth acting on


def summarize_outcomes(rows: List[dict]) -> List[dict]:
    """rows: {"skill_id", "source", "rating"} -> per-(skill, source) mean with a 95% CI.

    source is "after_suggestion" (practised the skill the agent suggested),
    "other_than_suggested" (came from a suggestion turn but picked another skill)
    or "self_selected" (no linked suggestion).
    """
    cells: Dict[tuple, List[int]] = {}
    for r in rows:
        if r.get("rating") is None:
            continue
        cells.setdefault((r["skill_id"], r["source"]), []).append(r["rating"])
    out = []
    for (skill_id, source), ratings in sorted(cells.items()):
        n = len(ratings)
        mean = sum(ratings) / n
        ci = None
        if n >= 2:
            sd = (sum((x - mean) ** 2 for x in ratings) / (n - 1)) ** 0.5
            # ponytail: normal-approx CI; small cells are flagged unpowered anyway.
            half = 1.96 * sd / n ** 0.5
            ci = [round(max(1.0, mean - half), 2), round(min(5.0, mean + half), 2)]
        out.append({
            "skill_id": skill_id,
            "title": _SKILL_INDEX.get(skill_id, {}).get("title", skill_id),
            "source": source,
            "n_rated": n,
            "mean_rating": round(mean, 2),
            "ci95": ci,
            "powered": n >= POWER_FLOOR,
        })
    return out


async def skill_outcome_report() -> dict:
    """Join rated practices to the agent message that suggested them, then summarise."""
    from bson import ObjectId

    practices = await get_collection("skill_practices").find(
        {"rating": {"$ne": None}}, {"skill_id": 1, "rating": 1, "message_id": 1}
    ).to_list(length=None)
    ids = [ObjectId(p["message_id"]) for p in practices if ObjectId.is_valid(p.get("message_id") or "")]
    suggested = {
        str(m["_id"]): ((m.get("metadata") or {}).get("suggested_skill") or {}).get("id")
        for m in await get_collection("messages").find(
            {"_id": {"$in": ids}}, {"metadata.suggested_skill": 1}
        ).to_list(length=None)
    }
    rows = []
    for p in practices:
        mid = p.get("message_id")
        if mid not in suggested or suggested[mid] is None:
            source = "self_selected"
        elif suggested[mid] == p["skill_id"]:
            source = "after_suggestion"
        else:
            source = "other_than_suggested"
        rows.append({"skill_id": p["skill_id"], "source": source, "rating": p["rating"]})
    return {
        "power_floor": POWER_FLOOR,
        "note": "Read-only. Ratings are in-the-moment and sycophancy-prone; cells below "
                "the power floor are not powered for decisions. The live policy is unchanged.",
        "total_rated": len(rows),
        "cells": summarize_outcomes(rows),
    }


if __name__ == "__main__":
    rows = [{"skill_id": "tipp", "source": "after_suggestion", "rating": r} for r in (4, 5, 3, 4)]
    rows += [{"skill_id": "tipp", "source": "self_selected", "rating": 2},
             {"skill_id": "give", "source": "after_suggestion", "rating": None}]
    cells = summarize_outcomes(rows)
    assert len(cells) == 2, cells  # unrated row dropped
    a = next(c for c in cells if c["source"] == "after_suggestion")
    assert a["n_rated"] == 4 and a["mean_rating"] == 4.0 and not a["powered"]
    assert 1.0 <= a["ci95"][0] < 4.0 < a["ci95"][1] <= 5.0
    s = next(c for c in cells if c["source"] == "self_selected")
    assert s["ci95"] is None  # n=1 has no interval
    big = summarize_outcomes([{"skill_id": "give", "source": "self_selected", "rating": 5}] * POWER_FLOOR)
    assert big[0]["powered"] and big[0]["ci95"] == [5.0, 5.0]
    print("summarize_outcomes: all checks passed")
