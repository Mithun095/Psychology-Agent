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
from core.enums import CRISIS_ORDER  # brain package, on sys.path via app.services.brain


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

# Columbia Suicide Severity Rating Scale — brief screener (publicly available version,
# Columbia Lighthouse Project). Binary Yes/No questions; any "Yes" to Q2-Q6 is a flag.
# Q1 = passive ideation; Q2-Q5 = active ideation intensity; Q6 = prior attempt/behavior.
_CSSRS = {
    "id": "cssrs",
    "title": "C-SSRS",
    "subtitle": "Suicide Risk Screener",
    "intro": "The following questions ask about thoughts and feelings you may have had. Please answer honestly — your answers help us make sure you're safe.",
    "options": [
        {"label": "No", "value": 0},
        {"label": "Yes", "value": 1},
    ],
    "questions": [
        "Have you wished you were dead or wished you could go to sleep and not wake up?",
        "Have you had any actual thoughts of killing yourself?",
        "Have you been thinking about how you might do this (a method)?",
        "Have you had thoughts of suicide and had some intention of acting on them?",
        "Have you started to work out or worked out the details of how to kill yourself, and do you intend to carry out this plan?",
        "Have you done anything, started to do anything, or prepared to do anything to end your life?",
    ],
    "max_score": 6,
    "bands": [
        (0, 0, "none", "No significant suicide risk indicators reported."),
        (1, 1, "low", "You mentioned passive thoughts. You're not alone — please share more with a professional when you feel ready."),
        (2, 3, "moderate", "Your answers suggest some suicidal thoughts. Please consider speaking with a mental health professional soon."),
        (4, 6, "high", "Your answers indicate serious risk. Please reach out to a crisis line or a professional right now — you deserve support."),
    ],
    # Graded by the most severe item endorsed (Columbia screener triage), not by the
    # count of yeses: the band value is the 1-based index of the highest "Yes".
    "band_by_highest_item": True,
    # Any of Q2-Q6 (indices 1-5, 0-based) endorsed triggers immediate crisis resources.
    "safety_item": None,
    "safety_items": [1, 2, 3, 4, 5],
}

SCREENERS: Dict[str, dict] = {
    "phq9": _PHQ9,
    "gad7": _GAD7,
    "cssrs": _CSSRS,
    "ema_sleep": _EMA_SLEEP,
    "ema_stress": _EMA_STRESS,
    "ema_energy": _EMA_ENERGY,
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
    opt_values = [o["value"] for o in defn["options"]]
    min_opt, max_opt = min(opt_values), max(opt_values)
    norm: List[int] = []
    for a in answers:
        try:
            v = int(a)
        except (TypeError, ValueError):
            raise ValueError("Answers must be integers")
        if v < min_opt or v > max_opt:
            raise ValueError(f"Answer {v} out of range {min_opt}..{max_opt}")
        norm.append(v)

    score = sum(norm)
    if defn.get("band_by_highest_item"):
        top = max((i + 1 for i, v in enumerate(norm) if v), default=0)
        label, interp = _band_for(defn, top)
    else:
        label, interp = _band_for(defn, score)

    # Safety flag: a specific item (or any of several items) endorsed at any level
    # triggers the crisis-resource bridge, independent of the total score.
    flagged = False
    si = defn.get("safety_item")
    safety_items = defn.get("safety_items")
    if safety_items is not None:
        flagged = any(norm[i] > 0 for i in safety_items if i < len(norm))
    elif si is not None and norm[si] > 0:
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
    sev = result.get("severity", "")
    if result.get("flagged"):
        # C-SSRS "high" severity or PHQ-9 item-9 daily/nearly-daily endorsement = high risk.
        if sev == "high":
            return "high"
        answers = result.get("answers", [])
        defn = SCREENERS[result["screener"]]
        si = defn.get("safety_item")
        if si is not None and si < len(answers) and answers[si] >= 2:
            return "high"
        return "medium"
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
    # rest of the product (and the next chat turn) is aware. Best-effort. Only ever
    # raises the level: a later mild screener must not clear an earlier high one.
    risk = _risk_for_result(result)
    if risk:
        try:
            await get_or_create_profile(user_id)
            lower = [lvl.value for lvl in CRISIS_ORDER[: CRISIS_ORDER.index(risk)]]
            await get_collection("profiles").update_one(
                {"user_id": user_id, "current_risk": {"$in": lower + [None]}},
                {"$set": {"current_risk": risk, "updated_at": datetime.utcnow()}},
            )
        except Exception as e:  # noqa: BLE001
            print(f"⚠ screener risk bridge skipped: {e}")

    # The non-negotiable safety behaviour: a flagged result surfaces crisis resources
    # immediately, routed to the user's region.
    if result["flagged"]:
        region = await _resolve_region_for_user(user_id)
        result["crisis_resources"] = crisis_resources_for(region)

    # C-SSRS intent / plan / preparation (graded "high") is imminent risk: like chat, it
    # goes to the clinician queue, not just a hotline list. Escalations are keyed by chat
    # session, so it rides on the member's latest conversation (or a new one) — that is
    # where a clinician who claims it will meet them.
    if screener_id == "cssrs" and result["severity"] == "high":
        try:
            result["escalated"] = await _escalate_screener(user_id)
        except Exception as e:  # noqa: BLE001 - the result + hotlines must still return
            print(f"⚠ screener escalation failed: {e}")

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
        # Stored results keep only the score: add the scale's title and maximum for every
        # reader (member history, clinician view, trend charts).
        d = SCREENERS.get(doc.get("screener"), {})
        doc.setdefault("title", d.get("title"))
        doc.setdefault("max_score", d.get("max_score"))
        out.append(doc)
    return out


async def _escalate_screener(user_id: str) -> bool:
    from app.services.chat import create_session, get_user_sessions, mark_crisis_detected, mark_escalated
    from app.services.escalation import brief_escalation, create_escalation
    from core.background import spawn
    from app.utils.websocket import manager
    latest = await get_user_sessions(user_id, 1)
    session_id = latest[0]["session_id"] if latest else (await create_session(user_id)).session_id
    await mark_crisis_detected(session_id)
    await mark_escalated(session_id)
    item, changed = await create_escalation(
        session_id, user_id, reason="C-SSRS screener: suicidal intent, plan or preparation endorsed",
        priority="high")
    if item and changed:
        await manager.notify_professionals({"type": "escalation", "item": item})
        spawn(brief_escalation(item["id"], user_id, session_id,
                                    "The member endorsed suicidal intent, a plan or preparatory behaviour "
                                    "on the C-SSRS screener (self-report) — a human should reach out now."),
                   "escalation brief")
    return True
