"""
Deterministic DBT skill-suggestion heuristic (no LLM call).

Maps a turn's already-computed analysis signals (mood, crisis level, intent,
clinical categories) to the single most relevant DBT skill, or None if nothing
fits well enough to be worth surfacing. Called from app/services/brain.py's
to_metadata() — never from the LangGraph pipeline itself, so it adds zero
latency and never touches AgentState.
"""

from typing import Dict, List, Optional

from core.enums import SIMPLE_INTENTS
from prompts.dbt_skills import DBT_MODULES

# id -> {"module_id", "title"}, built once from the catalogue so this file never
# duplicates skill metadata.
_SKILL_INDEX: Dict[str, Dict[str, str]] = {
    skill["id"]: {"module_id": module["id"], "title": skill["title"]}
    for module in DBT_MODULES
    for skill in module["skills"]
}

_BENIGN_INTENTS = SIMPLE_INTENTS
_ACUTE_CRISIS = frozenset({"high", "critical"})


def _suggestion(skill_id: str) -> Optional[Dict[str, str]]:
    meta = _SKILL_INDEX.get(skill_id)
    if not meta:
        return None
    return {"id": skill_id, "module_id": meta["module_id"], "title": meta["title"]}


def suggest_skill(
    mood: str,
    crisis_level: str,
    intent: str,
    clinical_categories: Optional[List[str]] = None,
) -> Optional[Dict[str, str]]:
    """Return {"id", "module_id", "title"} for the best-matching DBT skill, or None."""
    try:
        crisis_level = (crisis_level or "none").lower()
        intent = (intent or "other").lower()
        mood = (mood or "neutral").lower()
        categories = {c.lower() for c in (clinical_categories or [])}

        if crisis_level in _ACUTE_CRISIS:
            return None  # crisis template + hotlines already own this turn
        if intent in _BENIGN_INTENTS:
            return None  # benign turns get no nudge

        # Specific mood/category matches first — "anxiety" is a common secondary
        # category tag alongside other moods, so its catch-all (below) must not
        # shadow a more specific match (e.g. confused+anxiety should still get
        # wise-mind, not tipp).
        if mood == "anxious":
            return _suggestion("check-the-facts")
        if mood == "overwhelmed":
            return _suggestion("tipp" if crisis_level in ("low", "medium") else "accepts")
        if "relationship" in categories:
            return _suggestion("dear-man")
        if mood == "angry":
            return _suggestion("opposite-action")
        if mood == "lonely" or "loneliness" in categories:
            return _suggestion("give")
        if mood == "confused":
            return _suggestion("wise-mind")
        if mood == "sad" and "depression" in categories:
            return _suggestion("accepts")
        # Generic fallback: "anxiety" tagged as a category with no more specific
        # mood/category match above.
        if "anxiety" in categories:
            return _suggestion("tipp" if crisis_level in ("low", "medium") else "accepts")
        return None
    except Exception:
        return None


if __name__ == "__main__":
    cases = [
        (("overwhelmed", "medium", "vent", []), "tipp"),
        (("overwhelmed", "none", "vent", []), "accepts"),
        (("sad", "none", "vent", ["relationship"]), "dear-man"),
        (("angry", "none", "vent", []), "opposite-action"),
        (("anxious", "none", "advice", []), "check-the-facts"),
        (("anxious", "none", "advice", ["anxiety"]), "check-the-facts"),
        (("confused", "none", "vent", ["anxiety", "stress"]), "wise-mind"),
        (("sad", "none", "vent", ["relationship", "anxiety"]), "dear-man"),
        (("sad", "none", "vent", ["loneliness"]), "give"),
        (("neutral", "low", "advice", ["anxiety"]), "tipp"),
        (("neutral", "none", "advice", ["anxiety"]), "accepts"),
        (("lonely", "none", "vent", []), "give"),
        (("confused", "none", "vent", []), "wise-mind"),
        (("sad", "none", "vent", ["depression"]), "accepts"),
        (("neutral", "none", "smalltalk", []), None),
        (("sad", "critical", "crisis", []), None),
    ]
    failures = 0
    for (mood, crisis, intent, cats), expected_id in cases:
        result = suggest_skill(mood, crisis, intent, cats)
        got_id = result["id"] if result else None
        status = "OK" if got_id == expected_id else "FAIL"
        if status == "FAIL":
            failures += 1
        print(f"{status}: mood={mood!r} crisis={crisis!r} intent={intent!r} categories={cats!r} -> {got_id!r} (expected {expected_id!r})")
    print(f"\n{len(cases) - failures}/{len(cases)} passed")
    if failures:
        raise SystemExit(1)
