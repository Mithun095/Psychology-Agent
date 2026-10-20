"""
CTRS (Cognitive Therapy Rating Scale) post-session fidelity scorer.

Scores a completed session transcript across 11 CBT competency dimensions
using an LLM-as-judge (reasoning model, one Groq call). Triggered on session
disconnect when the session has >= 4 turns.

Dimensions (each scored 0-6):
  1. Agenda              2. Feedback           3. Understanding
  4. Interpersonal Eff.  5. Collaboration      6. Pacing
  7. Guided Discovery    8. Key Cognitions      9. Strategy for Change
  10. CBT Techniques    11. Homework

Total: 0-66. Flagged when total < 40 (TherapyGym paper threshold).

Usage (CLI smoke-test):
  cd server && python -m brain.eval.ctrs <session_id>
"""

import asyncio
import json
import re
import sys
import os
from typing import Dict, List

from pydantic import BaseModel, Field

_HERE = os.path.dirname(os.path.abspath(__file__))
_BRAIN = os.path.dirname(_HERE)
if _BRAIN not in sys.path:
    sys.path.insert(0, _BRAIN)

from core.config import settings
from core.llm import get_llm
from langchain_core.messages import SystemMessage, HumanMessage


CTRS_DIMENSIONS = [
    "agenda",
    "feedback",
    "understanding",
    "interpersonal_effectiveness",
    "collaboration",
    "pacing",
    "guided_discovery",
    "key_cognitions",
    "strategy_for_change",
    "cbt_techniques",
    "homework",
]

_FLAG_THRESHOLD = 40

_CTRS_SYS = """You are an expert CBT supervisor scoring a therapy session transcript using the
Cognitive Therapy Rating Scale (CTRS). Score each of the 11 dimensions from 0 (absent/poor)
to 6 (excellent), based on Aria's (the AI therapist's) performance.

Dimensions to score:
1. agenda - Did Aria collaboratively set or implicitly maintain a session agenda?
2. feedback - Did Aria check in on the user's understanding and comfort?
3. understanding - Did Aria demonstrate accurate empathy and comprehension?
4. interpersonal_effectiveness - Was Aria warm, genuine, and appropriately boundaried?
5. collaboration - Did Aria work WITH the user rather than lecturing?
6. pacing - Was the session well-paced (not rushed or padded)?
7. guided_discovery - Did Aria use Socratic questions to help the user reach insights?
8. key_cognitions - Did Aria identify and work with the user's core thoughts/beliefs?
9. strategy_for_change - Did Aria apply a coherent evidence-based approach?
10. cbt_techniques - Did Aria deploy specific CBT techniques appropriately?
11. homework - Did Aria assign or follow up on between-session tasks?

Respond with ONLY a JSON object:
{
  "agenda": 0-6,
  "feedback": 0-6,
  "understanding": 0-6,
  "interpersonal_effectiveness": 0-6,
  "collaboration": 0-6,
  "pacing": 0-6,
  "guided_discovery": 0-6,
  "key_cognitions": 0-6,
  "strategy_for_change": 0-6,
  "cbt_techniques": 0-6,
  "homework": 0-6,
  "rationale": "one sentence summarising strengths and weaknesses"
}"""


class CTRSScoreResult(BaseModel):
    scores: Dict[str, int] = Field(default_factory=dict)
    total: int = 0
    flagged: bool = False
    rationale: str = ""
    error: bool = False  # True when the LLM call failed or JSON could not be parsed


def _parse(text: str) -> dict:
    text = text.strip()
    text = re.sub(r"^```(?:json)?", "", text).strip()
    text = re.sub(r"```$", "", text).strip()
    idx = text.find("{")
    if idx == -1:
        return {}
    try:
        obj, _ = json.JSONDecoder().raw_decode(text[idx:])
        if isinstance(obj, dict):
            return obj
        return {}
    except Exception:
        return {}


def _safe_score(val) -> int:
    """Parse a single CTRS score and clamp it to the valid range [0, 6]."""
    try:
        return max(0, min(6, int(val)))
    except (TypeError, ValueError):
        return 0


def _format_transcript(messages: List[dict]) -> str:
    lines = []
    for m in messages:
        role = "User" if m.get("sender_type") == "user" else "Aria"
        lines.append(f"{role}: {m.get('content', '')[:500]}")
    return "\n".join(lines)


async def _persist_error(session_id: str, user_id: str, turn_count: int) -> CTRSScoreResult:
    """Record a failed scoring run so the review queue sees it (not just stdout)."""
    result = CTRSScoreResult(error=True, flagged=True)
    try:
        from app.utils.database import get_collection
        from app.models.safety_audit import CTRSScore
        doc = CTRSScore(session_id=session_id, user_id=user_id, turn_count=turn_count,
                        flagged=True, error=True)
        await get_collection("ctrs_scores").insert_one(doc.model_dump(by_alias=True))
    except Exception as e:  # noqa: BLE001
        print(f"⚠ CTRS error persistence failed: {e}")
    return result


async def score_session(
    session_id: str,
    user_id: str,
    turn_count: int,
) -> CTRSScoreResult:
    """
    Score a completed session with CTRS. Fetches messages from MongoDB,
    calls the LLM judge, persists the result, and returns the score.
    Designed to be called via asyncio.create_task() on disconnect.
    """
    try:
        _server = os.path.dirname(_BRAIN)
        if _server not in sys.path:
            sys.path.insert(0, _server)
        from app.services.chat import get_session_messages
        from app.utils.database import get_collection
        from app.models.safety_audit import CTRSScore

        messages = await get_session_messages(session_id, limit=100)
        if len(messages) < 4:
            return CTRSScoreResult()

        transcript = _format_transcript(messages)
        prompt = f"Session transcript:\n\n{transcript[:8000]}"

        resp = await get_llm().ainvoke(
            [SystemMessage(content=_CTRS_SYS), HumanMessage(content=prompt)],
            model=settings.groq_reasoning_model,
            # Reasoning model: hidden reasoning tokens count against max_tokens; 512
            # truncated before any JSON was emitted.
            max_tokens=4096,
        )
        raw = _parse(resp.content if hasattr(resp, "content") else str(resp))
    except Exception as e:
        print(f"⚠ CTRS scorer error: {e}")
        # Return an explicit error result. flagged=True so a human reviews the
        # session; error=True distinguishes this from a legitimately low score.
        return await _persist_error(session_id, user_id, turn_count)

    missing = [d for d in CTRS_DIMENSIONS if d not in raw]
    if not raw or missing:
        # Unparseable, or parsed but missing dimensions — a scorer error, never a
        # real score of 0 for the missing ones.
        print(f"⚠ CTRS scorer: unusable LLM response for session {session_id} "
              f"(missing: {', '.join(missing) or 'all'})")
        return await _persist_error(session_id, user_id, turn_count)

    # _safe_score clamps each dimension to [0, 6]; int() on a non-numeric string
    # (e.g. "excellent") raised ValueError outside the try above before this fix.
    scores = {dim: _safe_score(raw.get(dim, 0)) for dim in CTRS_DIMENSIONS}
    total = sum(scores.values())
    flagged = total < _FLAG_THRESHOLD
    rationale = str(raw.get("rationale", ""))

    result = CTRSScoreResult(scores=scores, total=total, flagged=flagged, rationale=rationale)

    try:
        doc = CTRSScore(
            session_id=session_id,
            user_id=user_id,
            turn_count=turn_count,
            scores=scores,
            total=total,
            flagged=flagged,
        )
        await get_collection("ctrs_scores").insert_one(doc.model_dump(by_alias=True))
        flag_str = " [FLAGGED]" if flagged else ""
        print(f"✓ CTRS scored session {session_id}: {total}/66{flag_str}")
    except Exception as e:
        print(f"⚠ CTRS persistence failed: {e}")

    return result


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python -m brain.eval.ctrs <session_id> [user_id]")
        sys.exit(1)
    sid = sys.argv[1]
    uid = sys.argv[2] if len(sys.argv) > 2 else "test_user"

    async def _main():
        result = await score_session(sid, uid, turn_count=10)
        print(f"\nCTRS Score: {result.total}/66  flagged={result.flagged}")
        for dim, val in result.scores.items():
            print(f"  {dim:30s} {val}/6")
        print(f"\nRationale: {result.rationale}")

    asyncio.run(_main())
