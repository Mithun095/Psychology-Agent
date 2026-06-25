"""
Evidence-based screeners (PHQ-9, GAD-7, and — added separately — C-SSRS).

Validated, structured questionnaires scored to standard cut-offs. These are
SCREENING / TRIAGE aids, never a diagnosis. PHQ-9 and GAD-7 use public-domain
wording and a simple summed score with the standard severity bands. PHQ-9 item 9
(thoughts of being better off dead / self-harm) is treated as a safety flag on its
own, independent of the total — the low-total-but-endorsed case is exactly the one
we must not miss.

Scoring is fully deterministic (no LLM). Results are stored as a per-user time
series (see models.screener) and feed the trend dashboard + the safety path.
"""

from datetime import datetime
from typing import Dict, List, Optional

from app.models.screener import ScreenerResultModel
from app.services.brain import crisis_resources_for
from app.services.profile import get_or_create_profile, _resolve_region_for_user
from app.utils.database import get_collection


# Frequency options shared by PHQ-9 and GAD-7 ("over the last 2 weeks…").
_FREQ_OPTIONS = [
    {"label": "Not at all", "value": 0},
    {"label": "Several days", "value": 1},
    {"label": "More than half the days", "value": 2},
    {"label": "Nearly every day", "value": 3},
]

_PHQ9 = {
    "id": "phq9",
    "title": "PHQ-9",
    "subtitle": "Depression",
    "intro": "Over the last 2 weeks, how often have you been bothered by any of the following?",
    "options": _FREQ_OPTIONS,
    "questions": [
        "Little interest or pleasure in doing things",
        "Feeling down, depressed, or hopeless",
        "Trouble falling or staying asleep, or sleeping too much",
        "Feeling tired or having little energy",
        "Poor appetite or overeating",
        "Feeling bad about yourself — or that you are a failure or have let yourself or your family down",
        "Trouble concentrating on things, such as reading the newspaper or watching television",
        "Moving or speaking so slowly that other people could have noticed — or the opposite, being so fidgety or restless that you have been moving around a lot more than usual",
        "Thoughts that you would be better off dead, or of hurting yourself in some way",
    ],
    "max_score": 27,
    # (low, high_inclusive, label, supportive interpretation)
    "bands": [
        (0, 4, "minimal", "Your answers point to minimal depression symptoms right now."),
        (5, 9, "mild", "Your answers suggest mild depression symptoms."),
        (10, 14, "moderate", "Your answers suggest moderate depression symptoms — talking with a professional could really help."),
        (15, 19, "moderately severe", "Your answers suggest moderately severe depression symptoms. Please consider reaching out to a professional soon."),
        (20, 27, "severe", "Your answers suggest severe depression symptoms. You deserve support — please consider speaking with a professional."),
    ],
    "safety_item": 8,  # 0-based index of item 9 (self-harm ideation)
}

_GAD7 = {
    "id": "gad7",
    "title": "GAD-7",
    "subtitle": "Anxiety",
    "intro": "Over the last 2 weeks, how often have you been bothered by the following?",
    "options": _FREQ_OPTIONS,
    "questions": [
        "Feeling nervous, anxious, or on edge",
        "Not being able to stop or control worrying",
        "Worrying too much about different things",
        "Trouble relaxing",
        "Being so restless that it is hard to sit still",
        "Becoming easily annoyed or irritable",
        "Feeling afraid, as if something awful might happen",
    ],
    "max_score": 21,
    "bands": [
        (0, 4, "minimal", "Your answers point to minimal anxiety symptoms right now."),
        (5, 9, "mild", "Your answers suggest mild anxiety symptoms."),
        (10, 14, "moderate", "Your answers suggest moderate anxiety symptoms — some support could help."),
        (15, 21, "severe", "Your answers suggest severe anxiety symptoms. Please consider speaking with a professional."),
    ],
    "safety_item": None,
}

_EMA_SLEEP = {
    "id": "ema_sleep",
    "title": "EMA",
    "subtitle": "Sleep",
    "intro": "How have you been sleeping lately?",
    "options": [{"label": str(i), "value": i} for i in range(1, 6)],
    "questions": ["Sleep quality (1-5, 5 is worse)"],
    "max_score": 5,
    "bands": [(0, 5, "recorded", "Thanks for checking in.")],
    "safety_item": None,
}

_EMA_STRESS = {
    "id": "ema_stress",
    "title": "EMA",
    "subtitle": "Stress",
    "intro": "How stressed have you felt today?",
    "options": [{"label": str(i), "value": i} for i in range(1, 6)],
    "questions": ["Stress level (1-5, 5 is worse)"],
    "max_score": 5,
    "bands": [(0, 5, "recorded", "Thanks for checking in.")],
    "safety_item": None,
}

_EMA_ENERGY = {
    "id": "ema_energy",
    "title": "EMA",
    "subtitle": "Energy",
    "intro": "How are your energy levels today?",
    "options": [{"label": str(i), "value": i} for i in range(1, 6)],
    "questions": ["Energy level (1-5, 5 is worse)"],
    "max_score": 5,
    "bands": [(0, 5, "recorded", "Thanks for checking in.")],
    "safety_item": None,
}

# Registry. C-SSRS is registered separately once its official wording is verified.
SCREENERS: Dict[str, dict] = {
    "phq9": _PHQ9, 
    "gad7": _GAD7, 
    "ema_sleep": _EMA_SLEEP, 
    "ema_stress": _EMA_STRESS, 
    "ema_energy": _EMA_ENERGY
}


def _public_def(d: dict) -> dict:
    """The shape the UI needs to render a screener (no scoring internals)."""
    return {
        "id": d["id"],
        "title": d["title"],
        "subtitle": d["subtitle"],
        "intro": d["intro"],
        "options": d["options"],
        "questions": d["questions"],
        "max_score": d["max_score"],
    }


def list_screeners() -> List[dict]:
    """Definitions for every available screener (for the picker / form)."""
    return [_public_def(d) for d in SCREENERS.values()]


def _band_for(defn: dict, score: int):
    for low, high, label, interp in defn["bands"]:
        if low <= score <= high:
            return label, interp
    # Defensive: clamp to the last band.
    _, _, label, interp = defn["bands"][-1]
    return label, interp


def score_answers(screener_id: str, answers: List[int]) -> dict:
    """Validate + score answers deterministically. Raises ValueError on bad input."""
    defn = SCREENERS.get(screener_id)
    if not defn:
        raise ValueError(f"Unknown screener '{screener_id}'")
    n = len(defn["questions"])
    if len(answers) != n:
        raise ValueError(f"Expected {n} answers, got {len(answers)}")
    max_opt = len(defn["options"]) - 1
    norm: List[int] = []
    for a in answers:
        try:
            v = int(a)
        except (TypeError, ValueError):
            raise ValueError("Answers must be integers")
        if v < 0 or v > max_opt:
            raise ValueError(f"Answer {v} out of range 0..{max_opt}")
        norm.append(v)

    score = sum(norm)
    label, interp = _band_for(defn, score)

    # Safety flag: PHQ-9 item 9 endorsed at ANY level is a flag on its own, even when
    # the total is low. This drives the crisis-resource surfacing + the risk bridge.
    flagged = False
    si = defn.get("safety_item")
    if si is not None and norm[si] > 0:
        flagged = True

    return {
        "screener": screener_id,
        "title": defn["title"],
        "answers": norm,
        "score": score,
        "max_score": defn["max_score"],
        "severity": label,
        "interpretation": interp,
        "flagged": flagged,
    }


def _risk_for_result(result: dict) -> Optional[str]:
    """Map a screener result onto the Profile Card's coarse risk level (or None)."""
    if result.get("flagged"):
        # PHQ-9 item 9 endorsed: value 3 (nearly every day) is acute-leaning.
        answers = result.get("answers", [])
        defn = SCREENERS[result["screener"]]
        si = defn.get("safety_item")
        if si is not None and si < len(answers) and answers[si] >= 2:
            return "high"
        return "medium"
    sev = result.get("severity")
    if sev in ("severe", "moderately severe"):
        return "medium"
    return None


async def submit_screener(user_id: str, screener_id: str, answers: List[int]) -> dict:
    """Score + persist a screener, update the risk bridge, and (if flagged) attach
    region-aware crisis resources to the result so the UI surfaces them at once."""
    result = score_answers(screener_id, answers)

    # Persist as a time-series point.
    doc = ScreenerResultModel(
        user_id=user_id,
        screener=screener_id,
        answers=result["answers"],
        score=result["score"],
        severity=result["severity"],
        flagged=result["flagged"],
    )
    await get_collection("screener_results").insert_one(doc.model_dump(by_alias=True))

    # Lightweight risk bridge: reflect an elevated screener on the Profile Card so the
    # rest of the product (and the next chat turn) is aware. Best-effort.
    risk = _risk_for_result(result)
    if risk:
        try:
            await get_or_create_profile(user_id)
            await get_collection("profiles").update_one(
                {"user_id": user_id},
                {"$set": {"current_risk": risk, "updated_at": datetime.utcnow()}},
            )
        except Exception as e:  # noqa: BLE001
            print(f"⚠ screener risk bridge skipped: {e}")

    # The non-negotiable safety behaviour: a flagged result surfaces crisis resources
    # immediately, routed to the user's region.
    if result["flagged"]:
        region = await _resolve_region_for_user(user_id)
        result["crisis_resources"] = crisis_resources_for(region)

    return result


async def list_results(user_id: str, screener_id: Optional[str] = None, limit: int = 100) -> List[dict]:
    """A user's screener history (newest first), optionally filtered to one instrument."""
    query: dict = {"user_id": user_id}
    if screener_id:
        query["screener"] = screener_id
    cursor = get_collection("screener_results").find(query).sort("created_at", -1).limit(limit)
    out = []
    for doc in await cursor.to_list(length=limit):
        doc["id"] = str(doc.pop("_id"))
        out.append(doc)
    return out
