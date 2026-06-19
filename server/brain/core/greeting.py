"""
Session-opening greeting.

Instead of a fixed "Hi, I'm Aria" every time, this crafts the first message from
the user's rolling Profile Card so a returning person is met with continuity
("good to see you again — last time you mentioned …"), while a brand-new person
gets a warm, no-pressure welcome. Falls back to a friendly template on any error,
and never references "profiles", risk levels, or raw data.
"""

import re
from typing import Optional

from langchain_core.messages import SystemMessage, HumanMessage

from core.config import settings
from core.llm import get_llm
from core import trace

# Warm welcome for someone with no history yet (no LLM call needed).
NEW_USER_GREETING = (
    "Hi, I'm Aria 🌿 I'm really glad you're here. This is a private, judgement-free "
    "space — there's no wrong place to start. How are you feeling today?"
)

# Used if the LLM is unavailable but we know the person has talked before.
RETURNING_FALLBACK = (
    "Hey, it's good to see you again 🌿 I'm right here whenever you're ready. "
    "How have you been since we last talked?"
)

_GREETING_SYS = """You are Aria, a warm, caring companion in a mental-health support chat.
Write the FIRST message to someone who has talked with you before, reopening the chat.

Rules:
- 1-3 short sentences, warm and genuinely glad to see them. A little lightness or one
  fitting emoji is welcome.
- Gently reference what was on their mind last time IF it helps them feel remembered —
  naturally, the way a caring friend would ("last time you mentioned exams were rough —
  how's that been?"). Do not list facts mechanically.
- Always invite them to share how they're doing right now.
- Never mention "profile", "data", "records", risk levels, or that you analysed anything.
- Never be clinical, alarming, or pushy. Just warm and welcoming.
Return ONLY the greeting text — no quotes, no preamble."""


def _strip(text: str) -> str:
    text = re.sub(r"<think>.*?</think>", "", text or "", flags=re.DOTALL).strip()
    return text.strip('"').strip()


def _context(profile: dict) -> str:
    summary = (profile.get("rolling_summary") or "").strip()
    key_facts = [f for f in (profile.get("key_facts") or []) if f][:5]
    issues = [c for c in (profile.get("issue_categories") or []) if c][:4]
    trend = profile.get("mood_trend") or []
    last_mood = (trend[-1].get("mood") if trend else "") or ""

    parts = []
    if summary:
        parts.append(f"What's been going on for them (rolling summary): {summary}")
    if key_facts:
        parts.append("A few things they've shared: " + "; ".join(key_facts))
    if issues:
        parts.append("Themes that have come up: " + ", ".join(issues))
    if last_mood:
        parts.append(f"How they seemed last time: {last_mood}")
    return "\n".join(parts)


def _is_returning(profile: Optional[dict]) -> bool:
    if not profile:
        return False
    if int(profile.get("turn_count", 0) or 0) <= 0:
        return False
    return bool(
        (profile.get("rolling_summary") or "").strip()
        or profile.get("key_facts")
        or profile.get("issue_categories")
    )


async def greet(profile: Optional[dict]) -> str:
    """Craft the opening message for a session, personalised from the Profile Card."""
    if not _is_returning(profile):
        return NEW_USER_GREETING

    context = _context(profile or {})
    if not context:
        return RETURNING_FALLBACK

    try:
        with trace.label("greeter"):
            resp = await get_llm().ainvoke(
                [SystemMessage(content=_GREETING_SYS), HumanMessage(content=context)],
                model=settings.groq_fast_model,
            )
        return _strip(resp.content) or RETURNING_FALLBACK
    except Exception as e:  # noqa: BLE001
        print(f"⚠ greeting generation skipped: {e}")
        return RETURNING_FALLBACK
